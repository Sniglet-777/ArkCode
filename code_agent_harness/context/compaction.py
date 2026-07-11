"""上下文压缩管线：多层级策略控制 token 预算。

对应 s20_comprehensive/code.py 中的：
- tool_result_budget()  → 大输出持久化到磁盘
- snip_compact()        → 丢弃中间消息，保留头尾 tool_use/tool_result 对
- micro_compact()       → 替换旧 tool result 为占位符
- compact_history()     → 写 transcript + LLM 摘要
- reactive_compact()    → prompt-too-long 时触发的紧急压缩
- estimate_size()       → JSON 序列化估算消息大小
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from code_agent_harness.context.invariants import validate_message_invariants
from code_agent_harness.llm.base import LLMClient, LLMRequest, Message
from code_agent_harness.persistence.artifact_store import ArtifactStore

# ── 工具函数 ──


def estimate_size(messages: list[Message]) -> int:
    """估算消息列表的 JSON 序列化大小（字节）。"""
    if not messages:
        return 0
    return len(json.dumps([m.content for m in messages], default=str))


def block_type(block: dict[str, Any]) -> str | None:
    """获取 content block 的类型。"""
    return block.get("type") if isinstance(block, dict) else None


def message_has_tool_use(message: Message) -> bool:
    """检查 assistant 消息是否包含 tool_use blocks。"""
    if message.role != "assistant":
        return False
    if message.raw_content_blocks:
        return any(b.get("type") == "tool_use" for b in message.raw_content_blocks)
    return False


def is_tool_result_message(message: Message) -> bool:
    """检查消息是否为 tool_result。"""
    if message.role == "tool":
        return True
    if message.raw_content_blocks:
        return any(b.get("type") == "tool_result" for b in message.raw_content_blocks)
    return False


def _get_tool_use_id_from_blocks(blocks: list[dict[str, Any]]) -> str | None:
    """从 tool_result blocks 中提取 tool_use_id。"""
    for b in blocks:
        if b.get("type") == "tool_result":
            return b.get("tool_use_id")
    return None


# ── 压缩管线 ──


class CompactionPipeline:
    """多层级上下文压缩管线。

    压缩策略（按优先级从低到高）：
    1. tool_result_budget: 持久化大输出到磁盘，替换为预览
    2. snip_compact: 丢弃中间消息（保留头尾）
    3. micro_compact: 替换旧 tool result 为占位符
    4. compact_history: LLM 摘要压缩（最激进）
    5. reactive_compact: prompt-too-long 时的紧急压缩
    """

    def __init__(
        self,
        llm: LLMClient,
        root: Path,
        context_limit: int = 120_000,
        keep_recent_tool_results: int = 4,
        persist_threshold: int = 30_000,
        max_tool_result_budget: int = 200_000,
    ) -> None:
        self.llm = llm
        self.root = root
        self.context_limit = context_limit
        self.keep_recent_tool_results = keep_recent_tool_results
        self.persist_threshold = persist_threshold
        self.max_tool_result_budget = max_tool_result_budget
        self.artifacts = ArtifactStore(root)

    def compact(self, messages: list[Message], model: str = "") -> list[Message]:
        """主压缩入口：按层级逐步压缩，直到低于 context_limit。"""
        if not messages:
            return messages

        # 第一层：大输出持久化
        messages = self.tool_result_budget(messages)

        # 第二层：中间消息裁剪
        messages = self.snip_compact(messages)

        # 第三层：旧 tool result 替换
        messages = self.micro_compact(messages)


        # 第四层：如果仍然超标，用 LLM 摘要压缩
        if estimate_size(messages) > self.context_limit:
            messages = self.compact_history(messages, model)

        validate_message_invariants(messages)
        return messages

    def tool_result_budget(self, messages: list[Message]) -> list[Message]:
        """持久化大 tool 输出到磁盘，替换为预览。

        当最后一条 user 消息中 tool_result 的总大小超过 max_tool_result_budget 时，
        将最大的输出持久化到磁盘并替换为预览文本。
        """
        if not messages:
            return messages

        last = messages[-1]
        if last.role != "tool" or not last.raw_content_blocks:
            return messages

        # 找到所有 tool_result blocks
        tool_results = [
            (i, b) for i, b in enumerate(last.raw_content_blocks)
            if b.get("type") == "tool_result"
        ]
        total = sum(len(str(b.get("content", ""))) for _, b in tool_results)

        if total <= self.max_tool_result_budget:
            return messages

        # 按大小降序，逐个持久化直到低于预算
        for _, block in sorted(
            tool_results,
            key=lambda pair: len(str(pair[1].get("content", ""))),
            reverse=True,
        ):
            if total <= self.max_tool_result_budget:
                break
            text = str(block.get("content", ""))
            if len(text) > self.persist_threshold:
                tool_use_id = block.get("tool_use_id", "unknown")
                path = self.artifacts.write_text("tool-results", text, suffix=f"_{tool_use_id}.txt")
                block["content"] = (
                    f"<persisted-output>\nFull output: {path}\n"
                    f"Preview:\n{text[:2000]}\n</persisted-output>"
                )
            total = sum(len(str(b.get("content", ""))) for _, b in tool_results)

        # 更新 content 文本摘要
        last.content = "\n".join(
            str(b.get("content", ""))[:200] for b in last.raw_content_blocks
            if b.get("type") == "tool_result"
        )
        return messages

    def micro_compact(self, messages: list[Message]) -> list[Message]:
        """替换旧 tool result 为占位符，只保留最近 N 个。"""
        # 收集所有 tool result 消息的索引
        tool_result_indices = [
            i for i, msg in enumerate(messages)
            if is_tool_result_message(msg)
        ]

        if len(tool_result_indices) <= self.keep_recent_tool_results:
            return messages

        # 替换旧的 tool result
        for idx in tool_result_indices[:-self.keep_recent_tool_results]:
            msg = messages[idx]
            content_len = len(msg.content)
            if content_len > 100:
                msg.content = "[Earlier tool result compacted. Re-run if needed.]"
                # 清除 raw_content_blocks 以释放内存
                if msg.raw_content_blocks:
                    tool_use_id = _get_tool_use_id_from_blocks(msg.raw_content_blocks)
                    placeholder = "[Earlier tool result compacted. Re-run if needed.]"
                    if tool_use_id:
                        msg.raw_content_blocks = [
                            {
                                "type": "tool_result",
                                "tool_use_id": tool_use_id,
                                "content": placeholder,
                            }
                        ]
                    else:
                        msg.raw_content_blocks = []

        return messages

    def snip_compact(
        self,
        messages: list[Message],
        max_messages: int = 50,
    ) -> list[Message]:
        """丢弃中间消息，保留头部和尾部，确保 tool_use/tool_result 对完整。"""
        if len(messages) <= max_messages:
            return messages

        head_end = 3
        tail_start = len(messages) - (max_messages - 3)

        # 确保头部不以孤立的 tool_use 结尾
        if head_end > 0 and message_has_tool_use(messages[head_end - 1]):
            while head_end < len(messages) and is_tool_result_message(messages[head_end]):
                head_end += 1

        # 确保尾部不以孤立的 tool_result 开头
        if (tail_start > 0 and tail_start < len(messages)
                and is_tool_result_message(messages[tail_start])
                and message_has_tool_use(messages[tail_start - 1])):
            tail_start -= 1

        if head_end >= tail_start:
            return messages

        snipped = tail_start - head_end
        return (
            messages[:head_end]
            + [Message(role="user", content=f"[snipped {snipped} messages]")]
            + messages[tail_start:]
        )

    def compact_history(self, messages: list[Message], model: str = "") -> list[Message]:
        """用 LLM 对历史进行摘要压缩。

        将完整对话写入 transcript，然后请求 LLM 生成摘要。
        返回单条包含摘要的 user 消息。
        """
        # 写入 transcript 备份
        self._write_transcript(messages)

        # 用 LLM 生成摘要
        summary = self._summarize(messages, model)

        return [Message(role="user", content=f"[Compacted]\n\n{summary}")]

    def reactive_compact(self, messages: list[Message], model: str = "") -> list[Message]:
        """prompt-too-long 时的紧急压缩。

        保留摘要 + 最后几条消息（确保 tool_use/tool_result 对完整）。
        """
        # 写入 transcript 备份
        self._write_transcript(messages)

        # 尝试 LLM 摘要
        try:
            summary = self._summarize(messages, model)
        except Exception:
            summary = "Earlier conversation was trimmed after a prompt-too-long error."

        # 保留最后 5 条消息，确保 tool_use/tool_result 对完整
        tail_start = max(0, len(messages) - 5)
        if (tail_start > 0 and tail_start < len(messages)
                and is_tool_result_message(messages[tail_start])
                and message_has_tool_use(messages[tail_start - 1])):
            tail_start -= 1

        return [
            Message(role="user", content=f"[Reactive compact]\n\n{summary}"),
            *messages[tail_start:],
        ]

    def _write_transcript(self, messages: list[Message]) -> Path:
        """将完整消息历史写入 transcript 文件。"""
        transcript_dir = self.root / ".harness" / "transcripts"
        transcript_dir.mkdir(parents=True, exist_ok=True)
        path = transcript_dir / f"transcript_{int(time.time())}.jsonl"
        with path.open("w", encoding="utf-8") as f:
            for msg in messages:
                entry = {"role": msg.role, "content": msg.content}
                f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        return path

    def _summarize(self, messages: list[Message], model: str) -> str:
        """调用 LLM 对对话历史生成摘要。"""
        conversation = json.dumps(
            [{"role": m.role, "content": m.content} for m in messages],
            ensure_ascii=False, default=str,
        )[:80_000]

        prompt = (
            "Summarize this coding-agent conversation so work can continue. "
            "Preserve current goal, key findings, changed files, remaining work, "
            "and user constraints.\n\n" + conversation
        )

        request = LLMRequest(
            model=model,
            system=(
                "You are a conversation summarizer. Be concise but preserve all "
                "actionable information."
            ),
            messages=[Message(role="user", content=prompt)],
            tools=[],
            max_tokens=2_000,
        )

        response = self.llm.complete(request)
        return response.text or "(empty summary)"
