"""记忆系统性能测试 — 针对简历中声称的两个核心问题。

问题 1: 多轮任务里压缩会丢细节
  → 测试各层压缩后的关键事实保留率

问题 2: 新会话无状态
  → 测试长期记忆跨会话持久化 + system prompt 注入
"""

from __future__ import annotations

import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock

from code_agent_harness.context.compaction import CompactionPipeline, estimate_size
from code_agent_harness.context.history import HistoryProcessor
from code_agent_harness.context.manager import ContextManager
from code_agent_harness.context.memory import MemoryStore
from code_agent_harness.llm.base import LLMClient, LLMRequest, LLMResponse, Message, ToolSpec
from code_agent_harness.tools.registry import ToolRegistry


# ══════════════════════════════════════════════════════════════════════
# 问题 1: 压缩丢细节 — 关键事实保留率测试
# ══════════════════════════════════════════════════════════════════════


# ── 事实工厂 ──

FACTS = [
    ("auth_service.py", "文件名"),
    ("validate_token", "函数名"),
    ("JWT_SECRET_KEY", "变量名"),
    ("401 Unauthorized", "错误信息"),
    ("User prefers TypeScript", "用户约束"),
    ("TODO: add rate limiting", "遗留任务"),
    ("config.yaml", "配置文件"),
    ("def connect_db(host, port)", "函数签名"),
    ("DatabaseConnectionError", "异常类名"),
    ("batch_size=1000", "性能参数"),
]


def _inject_facts_into_messages(facts: list[tuple[str, str]], rounds: int = 20) -> list[Message]:
    """构造多轮会话，在 tool result 中注入关键事实。

    每条 tool result 超过 120 字符，确保 micro_compact 会处理它们。
    """
    messages: list[Message] = []
    fact_idx = 0
    for i in range(rounds):
        # user 提问
        messages.append(Message(role="user", content=f"帮我检查第 {i+1} 个问题"))
        # assistant 调用工具
        messages.append(Message(role="assistant", content=f"我来读取相关文件"))
        # tool result 包含一个关键事实（填充到 > 120 字符）
        fact_text, _ = facts[fact_idx % len(facts)]
        padding = "x" * 150  # 确保总长度 > 120
        messages.append(Message(
            role="tool",
            content=f"fact:{fact_text}:{padding}",
        ))
        fact_idx += 1
    return messages


def _check_facts_present(messages: list[Message], facts: list[tuple[str, str]]) -> dict[str, bool]:
    """检查每个事实是否在消息中可检索。"""
    combined = " ".join(m.content for m in messages)
    return {text: (text in combined) for text, _ in facts}


class TestCompactionFactRetention:
    """测试各层压缩后的关键事实保留率。"""

    def _make_pipeline(self, tmp_path, context_limit=1_000_000):
        llm = MagicMock()
        llm.complete.return_value = LLMResponse(
            text="会话摘要：检查了 auth_service.py，发现 validate_token 函数问题，"
                 "涉及 JWT_SECRET_KEY，报错 401 Unauthorized。用户偏好 TypeScript。"
                 "遗留 TODO: add rate limiting。配置在 config.yaml。"
                 "def connect_db(host, port) 函数签名需改。DatabaseConnectionError 异常。"
                 "batch_size=1000 参数需优化。"
        )
        return CompactionPipeline(
            llm=llm, root=tmp_path,
            context_limit=context_limit,
            keep_recent_tool_results=4,
        )

    def test_micro_compact_preserves_recent_facts(self, tmp_path: Path):
        """micro_compact 只替换旧 tool result，保留最近 4 个的事实。"""
        pipeline = self._make_pipeline(tmp_path)
        messages = _inject_facts_into_messages(FACTS, rounds=20)  # 60 messages

        # 记录压缩前最近 4 个 tool result 中的事实
        tool_msgs = [m for m in messages if m.role == "tool"]
        recent_facts_in = _check_facts_present(tool_msgs[-4:], FACTS)

        result = pipeline.micro_compact(list(messages))

        # 最近 4 个 tool result 的事实应全部保留
        tool_results = [m for m in result if m.role == "tool"]
        recent_facts_out = _check_facts_present(tool_results[-4:], FACTS)

        for fact, was_present in recent_facts_in.items():
            if was_present:
                assert recent_facts_out[fact], f"micro_compact 丢失了近期事实: {fact}"

    def test_micro_compact_drops_old_facts(self, tmp_path: Path):
        """micro_compact 会丢弃旧 tool result 中的事实（这是预期行为）。"""
        pipeline = self._make_pipeline(tmp_path)
        messages = _inject_facts_into_messages(FACTS, rounds=20)

        result = pipeline.micro_compact(list(messages))

        # 旧的 tool result 应被替换为占位符
        tool_results = [m for m in result if m.role == "tool"]
        compacted_count = sum(
            1 for m in tool_results[:-4]
            if "[Earlier tool result compacted" in m.content
        )
        assert compacted_count > 0, "micro_compact 应该替换旧 tool result"

    def test_snip_compact_preserves_head_and_tail(self, tmp_path: Path):
        """snip_compact 保留头尾消息中的事实。"""
        pipeline = self._make_pipeline(tmp_path)
        messages = _inject_facts_into_messages(FACTS, rounds=30)  # 90 messages

        # 头部第 1 个事实
        head_fact = FACTS[0][0]
        # 尾部最后 1 个事实
        tail_fact = FACTS[(30 - 1) % len(FACTS)][0]

        result = pipeline.snip_compact(list(messages), max_messages=20)

        combined = " ".join(m.content for m in result)
        assert head_fact in combined, f"snip_compact 丢失了头部事实: {head_fact}"
        assert tail_fact in combined, f"snip_compact 丢失了尾部事实: {tail_fact}"

    def test_compact_history_preserves_facts_in_summary(self, tmp_path: Path):
        """compact_history (L4) 的 LLM 摘要应保留所有关键事实。"""
        pipeline = self._make_pipeline(tmp_path, context_limit=100)  # force L4
        messages = _inject_facts_into_messages(FACTS, rounds=10)

        result = pipeline.compact_history(list(messages), model="test")

        # LLM mock 返回的摘要包含所有事实
        summary = result[0].content
        retained = sum(1 for text, _ in FACTS if text in summary)
        total = len(FACTS)

        # mock 摘要应包含大部分事实（允许 LLM 摘要有极少量遗漏）
        assert retained >= total - 1, f"L4 摘要仅保留 {retained}/{total} 个事实"
        assert "[Compacted]" in result[0].content

    def test_full_pipeline_retention_rate(self, tmp_path: Path):
        """完整管线：测量压缩前后的事实保留率。"""
        pipeline = self._make_pipeline(tmp_path, context_limit=1_000_000)
        messages = _inject_facts_into_messages(FACTS, rounds=20)

        facts_before = _check_facts_present(messages, FACTS)
        retained_before = sum(1 for v in facts_before.values() if v)

        result = pipeline.compact(list(messages))

        facts_after = _check_facts_present(result, FACTS)
        retained_after = sum(1 for v in facts_after.values() if v)

        compression_ratio = estimate_size(messages) / max(estimate_size(result), 1)

        # 记录保留率（不要求 100%，因为 micro_compact 会丢旧事实）
        retention_rate = retained_after / max(retained_before, 1)

        # 保留率应 > 0（至少尾部事实在）
        assert retained_after > 0, "压缩后不应丢失全部事实"
        # 近期事实应全部保留
        recent_facts = _check_facts_present(
            [m for m in result if m.role == "tool"][-4:], FACTS,
        )
        recent_retained = sum(1 for v in recent_facts.values() if v)
        assert recent_retained >= 3, "近期 tool result 中的事实应大部分保留"


# ══════════════════════════════════════════════════════════════════════
# 问题 2: 新会话无状态 — 长期记忆跨会话测试
# ══════════════════════════════════════════════════════════════════════


class TestCrossSessionMemory:
    """测试长期记忆跨会话持久化 + system prompt 注入。"""

    def test_memory_survives_new_session(self, tmp_path: Path):
        """会话 A 写入记忆，会话 B 能读取。"""
        store = MemoryStore(tmp_path)

        # 会话 A：写入记忆
        store.write("用户偏好 Python + pytest\n项目使用 FastAPI\n数据库: PostgreSQL")

        # 模拟会话结束（store 对象销毁）
        del store

        # 会话 B：新建 MemoryStore
        store_b = MemoryStore(tmp_path)
        content = store_b.read()

        assert "Python" in content
        assert "pytest" in content
        assert "FastAPI" in content
        assert "PostgreSQL" in content

    def test_memory_injected_into_system_prompt(self, tmp_path: Path):
        """记忆内容出现在 ContextManager.build_request() 的 system prompt 中。"""
        # 写入长期记忆
        memory = MemoryStore(tmp_path)
        memory.write("项目规范：所有函数必须有类型注解\n使用 ruff 格式化")

        # 新建 ContextManager（模拟新会话）
        ctx = ContextManager(tmp_path, model="test-model")
        tools = [ToolSpec(name="read_file", description="Read", input_schema={})]
        messages = [Message(role="user", content="帮我检查代码规范")]

        request = ctx.build_request(messages, tools)

        # system prompt 应包含记忆内容
        assert "类型注解" in request.system
        assert "ruff" in request.system

    def test_memory_not_in_messages(self, tmp_path: Path):
        """记忆注入在 system prompt 中，不在 messages 中。"""
        memory = MemoryStore(tmp_path)
        memory.write("关键信息：项目版本 v2.0")

        ctx = ContextManager(tmp_path, model="test")
        tools: list[ToolSpec] = []
        messages = [Message(role="user", content="hello")]

        request = ctx.build_request(messages, tools)

        # messages 不应包含记忆
        msg_contents = " ".join(m.content for m in request.messages)
        assert "v2.0" not in msg_contents
        # system 应包含记忆
        assert "v2.0" in request.system

    def test_empty_memory_no_crash(self, tmp_path: Path):
        """没有记忆文件时不应报错。"""
        ctx = ContextManager(tmp_path, model="test")
        tools: list[ToolSpec] = []
        messages = [Message(role="user", content="hello")]

        request = ctx.build_request(messages, tools)

        # system prompt 应正常生成（不含 Memory 段）
        assert "Memory:" not in request.system
        assert "You are a code agent" in request.system

    def test_memory_update_reflects_immediately(self, tmp_path: Path):
        """更新记忆后，下一次 build_request 立即生效。"""
        memory = MemoryStore(tmp_path)
        memory.write("旧记忆：项目用 Flask")

        ctx = ContextManager(tmp_path, model="test")
        tools: list[ToolSpec] = []
        messages = [Message(role="user", content="hello")]

        req1 = ctx.build_request(messages, tools)
        assert "Flask" in req1.system

        # 更新记忆
        memory.write("新记忆：项目迁移到 FastAPI")

        req2 = ctx.build_request(messages, tools)
        assert "FastAPI" in req2.system
        assert "Flask" not in req2.system

    def test_memory_persistence_across_context_managers(self, tmp_path: Path):
        """多个 ContextManager 实例共享同一记忆文件。"""
        memory = MemoryStore(tmp_path)
        memory.write("共享记忆：CI 用 GitHub Actions")

        # 实例 1
        ctx1 = ContextManager(tmp_path, model="test")
        tools: list[ToolSpec] = []
        req1 = ctx1.build_request([Message(role="user", content="hi")], tools)

        # 实例 2（模拟新会话）
        ctx2 = ContextManager(tmp_path, model="test")
        req2 = ctx2.build_request([Message(role="user", content="hi")], tools)

        assert "GitHub Actions" in req1.system
        assert "GitHub Actions" in req2.system


# ══════════════════════════════════════════════════════════════════════
# HistoryProcessor 截断精度测试
# ══════════════════════════════════════════════════════════════════════


class TestHistoryProcessorPrecision:
    """测试 HistoryProcessor 截断是否精确保护近期 tool result。"""

    def test_exact_keep_count_preserved(self):
        """最近 N 个 tool result 完全不截断。"""
        processor = HistoryProcessor(keep_recent_tool_results=3, max_message_chars=100)

        messages = []
        for i in range(10):
            messages.append(Message(role="user", content=f"ask {i}"))
            messages.append(Message(role="tool", content=f"result_{i}: " + "x" * 200))

        result = processor.process(messages)

        # 最后 3 个 tool result 完整保留
        tool_results = [(i, m) for i, m in enumerate(result) if m.role == "tool"]
        for _, msg in tool_results[-3:]:
            assert "[truncated]" not in msg.content

        # 其余 tool result 被截断
        for _, msg in tool_results[:-3]:
            assert "[truncated]" in msg.content

    def test_old_tool_result_truncated_recent_preserved(self):
        """旧 tool result 被截断，最近 N 个保留。"""
        processor = HistoryProcessor(keep_recent_tool_results=2, max_message_chars=100)

        messages = [
            Message(role="tool", content="old_result_1: " + "z" * 200),  # old → truncated
            Message(role="tool", content="old_result_2: " + "z" * 200),  # old → truncated
            Message(role="tool", content="recent_result_1: " + "z" * 200),  # keep
            Message(role="tool", content="recent_result_2: " + "z" * 200),  # keep
        ]

        result = processor.process(messages)

        assert "[truncated]" in result[0].content      # old, over limit
        assert "[truncated]" in result[1].content      # old, over limit
        assert "[truncated]" not in result[2].content  # recent, in keep set
        assert "[truncated]" not in result[3].content  # recent, in keep set

    def test_user_assistant_also_truncated_when_over_limit(self):
        """user/assistant 超长消息也会被截断（keep 仅保护 tool result）。"""
        processor = HistoryProcessor(keep_recent_tool_results=4, max_message_chars=100)

        messages = [
            Message(role="user", content="x" * 500),       # over limit, not tool → truncated
            Message(role="assistant", content="y" * 500),   # over limit, not tool → truncated
        ]

        result = processor.process(messages)

        assert "[truncated]" in result[0].content
        assert "[truncated]" in result[1].content

    def test_short_messages_not_truncated(self):
        """短消息不会被截断。"""
        processor = HistoryProcessor(keep_recent_tool_results=4, max_message_chars=100)

        messages = [
            Message(role="user", content="short question"),
            Message(role="assistant", content="short answer"),
            Message(role="tool", content="short result"),
        ]

        result = processor.process(messages)

        assert result[0].content == "short question"
        assert result[1].content == "short answer"
        assert result[2].content == "short result"

    def test_no_truncation_when_all_short(self):
        """所有消息都在限制内时不做任何截断。"""
        processor = HistoryProcessor(keep_recent_tool_results=4, max_message_chars=100)

        messages = [
            Message(role="user", content="short"),
            Message(role="tool", content="also short"),
        ]

        result = processor.process(messages)

        assert result[0].content == "short"
        assert result[1].content == "also short"
        assert all("[truncated]" not in m.content for m in result)
