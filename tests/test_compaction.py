"""Context Compaction 单元测试。

验证：
1. estimate_size 估算
2. block_type 工具函数
3. message_has_tool_use / is_tool_result_message
4. tool_result_budget 大输出持久化
5. micro_compact 旧 tool result 替换
6. snip_compact 中间消息裁剪（保留 tool_use/tool_result 对）
7. compact_history LLM 摘要 + transcript 写入
8. reactive_compact 紧急压缩
9. compact 主管线流程（含 L4 触发）
"""

from __future__ import annotations

import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

from code_agent_harness.context.compaction import (
    CompactionPipeline,
    _get_tool_use_id_from_blocks,
    block_type,
    estimate_size,
    is_tool_result_message,
    message_has_tool_use,
)
from code_agent_harness.llm.base import LLMResponse, Message


# ── 工具函数 ──


class TestHelperFunctions:
    def test_estimate_size_empty(self):
        assert estimate_size([]) == 0

    def test_estimate_size_basic(self):
        msgs = [Message(role="user", content="hello")]
        size = estimate_size(msgs)
        assert size > 0

    def test_estimate_size_multiple_messages(self):
        msgs = [
            Message(role="user", content="a" * 100),
            Message(role="assistant", content="b" * 200),
        ]
        size = estimate_size(msgs)
        assert size > 300  # includes JSON overhead

    def test_block_type_returns_type(self):
        assert block_type({"type": "tool_use"}) == "tool_use"
        assert block_type({"type": "tool_result"}) == "tool_result"

    def test_block_type_returns_none_for_non_dict(self):
        assert block_type("string") is None  # type: ignore[arg-type]
        assert block_type(42) is None  # type: ignore[arg-type]

    def test_block_type_returns_none_for_missing_type(self):
        assert block_type({"foo": "bar"}) is None

    def test_get_tool_use_id_from_blocks(self):
        blocks = [
            {"type": "text", "text": "hello"},
            {"type": "tool_result", "tool_use_id": "tu_42", "content": "out"},
        ]
        assert _get_tool_use_id_from_blocks(blocks) == "tu_42"

    def test_get_tool_use_id_returns_none_when_absent(self):
        blocks = [{"type": "text", "text": "hello"}]
        assert _get_tool_use_id_from_blocks(blocks) is None

    def test_message_has_tool_use_true(self):
        msg = Message(
            role="assistant", content="running...",
            raw_content_blocks=[
                {"type": "text", "text": "running..."},
                {"type": "tool_use", "id": "tu_1", "name": "bash", "input": {}},
            ],
        )
        assert message_has_tool_use(msg) is True

    def test_message_has_tool_use_false_text_only(self):
        msg = Message(role="assistant", content="hello")
        assert message_has_tool_use(msg) is False

    def test_message_has_tool_use_false_user_role(self):
        msg = Message(role="user", content="hello")
        assert message_has_tool_use(msg) is False

    def test_is_tool_result_message_role_tool(self):
        msg = Message(role="tool", content="output")
        assert is_tool_result_message(msg) is True

    def test_is_tool_result_message_with_blocks(self):
        msg = Message(
            role="user", content="output",
            raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_1", "content": "output"}],
        )
        assert is_tool_result_message(msg) is True

    def test_is_tool_result_message_false(self):
        msg = Message(role="user", content="hello")
        assert is_tool_result_message(msg) is False


# ── micro_compact ──


class TestMicroCompact:
    def _make_pipeline(self, keep_recent=2):
        llm = MagicMock()
        llm.complete.return_value = LLMResponse(text="summary")
        return CompactionPipeline(
            llm=llm, root=Path("/tmp/test"),
            keep_recent_tool_results=keep_recent,
        )

    def test_no_tool_results(self):
        pipeline = self._make_pipeline()
        msgs = [Message(role="user", content="hi"), Message(role="assistant", content="hello")]
        result = pipeline.micro_compact(msgs)
        assert len(result) == 2
        assert result[0].content == "hi"

    def test_within_keep_limit(self):
        pipeline = self._make_pipeline(keep_recent=3)
        msgs = [
            Message(role="tool", content="result 1"),
            Message(role="tool", content="result 2"),
        ]
        result = pipeline.micro_compact(msgs)
        assert result[0].content == "result 1"
        assert result[1].content == "result 2"

    def test_old_results_compacted(self):
        pipeline = self._make_pipeline(keep_recent=1)
        msgs = [
            Message(role="tool", content="x" * 200),  # old, long
            Message(role="tool", content="y" * 200),  # recent, keep
        ]
        result = pipeline.micro_compact(msgs)
        assert result[0].content == "[Earlier tool result compacted. Re-run if needed.]"
        assert result[1].content == "y" * 200  # preserved

    def test_short_results_not_compacted(self):
        pipeline = self._make_pipeline(keep_recent=1)
        msgs = [
            Message(role="tool", content="short"),  # < 120 chars, not compacted
            Message(role="tool", content="y" * 200),
        ]
        result = pipeline.micro_compact(msgs)
        assert result[0].content == "short"  # preserved (too short to compact)

    def test_preserves_tool_use_id_in_blocks(self):
        pipeline = self._make_pipeline(keep_recent=1)
        msgs = [
            Message(
                role="tool", content="x" * 200,
                raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_1", "content": "x" * 200}],
            ),
            Message(role="tool", content="y" * 200),
        ]
        result = pipeline.micro_compact(msgs)
        # raw blocks 应保留 tool_use_id
        assert result[0].raw_content_blocks[0]["tool_use_id"] == "tu_1"
        assert result[0].raw_content_blocks[0]["content"] == "[Earlier tool result compacted. Re-run if needed.]"

    def test_clears_blocks_when_no_tool_use_id(self):
        pipeline = self._make_pipeline(keep_recent=1)
        msgs = [
            Message(
                role="tool", content="x" * 200,
                raw_content_blocks=[{"type": "tool_result", "content": "x" * 200}],  # no tool_use_id
            ),
            Message(role="tool", content="y" * 200),
        ]
        result = pipeline.micro_compact(msgs)
        # no tool_use_id → blocks cleared
        assert result[0].raw_content_blocks == []

    def test_mixed_roles_only_tool_results_compacted(self):
        pipeline = self._make_pipeline(keep_recent=1)
        msgs = [
            Message(role="user", content="ask something"),
            Message(role="assistant", content="let me check"),
            Message(role="tool", content="x" * 200),
            Message(role="assistant", content="found it"),
            Message(role="tool", content="y" * 200),
        ]
        result = pipeline.micro_compact(msgs)
        # user/assistant messages untouched
        assert result[0].content == "ask something"
        assert result[1].content == "let me check"
        assert result[3].content == "found it"
        # old tool result compacted, recent kept
        assert result[2].content == "[Earlier tool result compacted. Re-run if needed.]"
        assert result[4].content == "y" * 200


# ── snip_compact ──


class TestSnipCompact:
    def _make_pipeline(self):
        llm = MagicMock()
        return CompactionPipeline(llm=llm, root=Path("/tmp/test"))

    def test_no_snip_when_under_limit(self):
        pipeline = self._make_pipeline()
        msgs = [Message(role="user", content="hi")] * 10
        result = pipeline.snip_compact(msgs, max_messages=50)
        assert len(result) == 10

    def test_snip_middle_messages(self):
        pipeline = self._make_pipeline()
        msgs = [Message(role="user", content=f"msg {i}") for i in range(100)]
        result = pipeline.snip_compact(msgs, max_messages=20)
        assert len(result) < 100
        # 头部 3 条保留
        assert result[0].content == "msg 0"
        assert result[1].content == "msg 1"
        assert result[2].content == "msg 2"
        # snip 通知
        snip_msg = result[3]
        assert "[snipped" in snip_msg.content
        # 尾部保留
        assert result[-1].content == "msg 99"

    def test_preserves_tool_use_tool_result_pair_at_head(self):
        pipeline = self._make_pipeline()
        msgs = [
            Message(role="user", content="ask"),
            Message(
                role="assistant", content="running...",
                raw_content_blocks=[{"type": "tool_use", "id": "tu_1", "name": "bash", "input": {}}],
            ),
            Message(role="tool", content="result"),  # tool_result 紧跟 tool_use
            *[Message(role="user", content=f"filler {i}") for i in range(97)],
        ]
        result = pipeline.snip_compact(msgs, max_messages=10)
        # head_end 应跳过 tool_result，确保 tool_use/tool_result 对完整
        # 前 3 条应保留（user, assistant with tool_use, tool result）
        assert result[0].content == "ask"
        assert result[1].role == "assistant"
        assert result[2].content == "result"

    def test_preserves_tool_result_at_tail(self):
        pipeline = self._make_pipeline()
        msgs = [Message(role="user", content=f"filler {i}") for i in range(95)]
        # 尾部添加 tool_use → tool_result 对
        msgs.append(Message(
            role="assistant", content="checking...",
            raw_content_blocks=[{"type": "tool_use", "id": "tu_1", "name": "bash", "input": {}}],
        ))
        msgs.append(Message(role="tool", content="final result"))
        result = pipeline.snip_compact(msgs, max_messages=10)
        # 尾部的 tool_use/tool_result 对应保持完整
        assert result[-1].content == "final result"
        assert result[-2].role == "assistant"

    def test_head_end_exceeds_tail_start_returns_unchanged(self):
        """When head_end >= tail_start after pair adjustments, return unchanged."""
        pipeline = self._make_pipeline()
        # Craft: 4 messages where head(3) + pair adjustment pushes head_end to 4,
        # and tail_start would be len-47 which is < head_end for small lists
        msgs = [
            Message(role="user", content="ask"),
            Message(role="assistant", content="thinking"),
            Message(
                role="assistant", content="run",
                raw_content_blocks=[{"type": "tool_use", "id": "tu_1", "name": "bash", "input": {}}],
            ),
            Message(role="tool", content="result"),
        ]
        # max_messages=3 → normally head_end=3, tail_start = 4-(3-3) = 4
        # but head_end gets adjusted to 4 (skip tool_result after tool_use)
        # then head_end (4) >= tail_start (4) → return unchanged
        result = pipeline.snip_compact(msgs, max_messages=3)
        assert len(result) == 4  # unchanged

    def test_snip_with_empty_messages(self):
        pipeline = self._make_pipeline()
        assert pipeline.snip_compact([], max_messages=50) == []


# ── tool_result_budget ──


class TestToolResultBudget:
    def _make_pipeline(self, budget=1000, persist_threshold=500, tmp_path=None):
        llm = MagicMock()
        return CompactionPipeline(
            llm=llm, root=tmp_path or Path("/tmp/test"),
            max_tool_result_budget=budget,
            persist_threshold=persist_threshold,
        )

    def test_no_persist_when_under_budget(self):
        pipeline = self._make_pipeline(budget=10000)
        msgs = [
            Message(role="user", content="hi"),
            Message(
                role="tool", content="small output",
                raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_1", "content": "small output"}],
            ),
        ]
        result = pipeline.tool_result_budget(msgs)
        assert result[1].raw_content_blocks[0]["content"] == "small output"

    def test_persists_large_output(self, tmp_path):
        pipeline = self._make_pipeline(budget=100, persist_threshold=50, tmp_path=tmp_path)
        large_content = "x" * 200
        msgs = [
            Message(
                role="tool", content=large_content,
                raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_1", "content": large_content}],
            ),
        ]
        result = pipeline.tool_result_budget(msgs)
        persisted = result[0].raw_content_blocks[0]["content"]
        assert "<persisted-output>" in persisted
        assert "Preview:" in persisted

    def test_no_persist_when_last_not_tool(self):
        pipeline = self._make_pipeline(budget=100)
        msgs = [Message(role="user", content="x" * 200)]
        result = pipeline.tool_result_budget(msgs)
        assert result[0].content == "x" * 200

    def test_no_persist_when_no_raw_blocks(self):
        pipeline = self._make_pipeline(budget=100)
        msgs = [Message(role="tool", content="x" * 200)]
        result = pipeline.tool_result_budget(msgs)
        # no raw_content_blocks → no-op
        assert result[0].content == "x" * 200

    def test_empty_messages(self):
        pipeline = self._make_pipeline()
        assert pipeline.tool_result_budget([]) == []

    def test_persists_multiple_large_blocks(self, tmp_path):
        pipeline = self._make_pipeline(budget=100, persist_threshold=50, tmp_path=tmp_path)
        blocks = [
            {"type": "tool_result", "tool_use_id": f"tu_{i}", "content": "y" * 200}
            for i in range(3)
        ]
        msgs = [Message(role="tool", content="big", raw_content_blocks=blocks)]
        result = pipeline.tool_result_budget(msgs)
        # at least one should be persisted
        persisted_count = sum(
            1 for b in result[0].raw_content_blocks
            if "<persisted-output>" in str(b.get("content", ""))
        )
        assert persisted_count >= 1


# ── compact_history ──


class TestCompactHistory:
    def test_generates_summary(self):
        llm = MagicMock()
        llm.complete.return_value = LLMResponse(text="User asked to fix a bug in main.py.")
        pipeline = CompactionPipeline(llm=llm, root=Path("/tmp/test"))

        msgs = [
            Message(role="user", content="fix the bug"),
            Message(role="assistant", content="I found the issue."),
        ]
        result = pipeline.compact_history(msgs, model="test-model")
        assert len(result) == 1
        assert "[Compacted]" in result[0].content
        assert "User asked to fix a bug" in result[0].content

    def test_calls_llm_for_summary(self):
        llm = MagicMock()
        llm.complete.return_value = LLMResponse(text="summary here")
        pipeline = CompactionPipeline(llm=llm, root=Path("/tmp/test"))

        msgs = [Message(role="user", content="test")]
        pipeline.compact_history(msgs)
        llm.complete.assert_called_once()


# ── reactive_compact ──


class TestReactiveCompact:
    def test_preserves_tail_messages(self):
        llm = MagicMock()
        llm.complete.return_value = LLMResponse(text="summary")
        pipeline = CompactionPipeline(llm=llm, root=Path("/tmp/test"))

        msgs = [Message(role="user", content=f"msg {i}") for i in range(20)]
        result = pipeline.reactive_compact(msgs)
        # 第一条是摘要
        assert "[Reactive compact]" in result[0].content
        # 后面是尾部消息
        assert len(result) <= 6  # 1 summary + 最多 5 tail

    def test_fallback_on_llm_failure(self):
        llm = MagicMock()
        llm.complete.side_effect = Exception("API error")
        pipeline = CompactionPipeline(llm=llm, root=Path("/tmp/test"))

        msgs = [Message(role="user", content=f"msg {i}") for i in range(10)]
        result = pipeline.reactive_compact(msgs)
        assert "prompt-too-long" in result[0].content

    def test_preserves_tool_use_tool_result_at_tail(self):
        llm = MagicMock()
        llm.complete.return_value = LLMResponse(text="summary")
        pipeline = CompactionPipeline(llm=llm, root=Path("/tmp/test"))

        msgs = [Message(role="user", content=f"filler {i}") for i in range(15)]
        msgs.append(Message(
            role="assistant", content="checking...",
            raw_content_blocks=[{"type": "tool_use", "id": "tu_1", "name": "bash", "input": {}}],
        ))
        msgs.append(Message(role="tool", content="result"))
        result = pipeline.reactive_compact(msgs)
        # tool_use/tool_result 对应保持完整
        assert result[-1].content == "result"
        assert result[-2].role == "assistant"


# ── compact 主管线 ──


class TestCompactPipeline:
    def test_returns_unchanged_when_small(self):
        llm = MagicMock()
        pipeline = CompactionPipeline(
            llm=llm, root=Path("/tmp/test"),
            context_limit=1_000_000,
        )
        msgs = [Message(role="user", content="hi")]
        result = pipeline.compact(msgs)
        assert len(result) == 1
        assert result[0].content == "hi"

    def test_applies_micro_compact(self):
        llm = MagicMock()
        pipeline = CompactionPipeline(
            llm=llm, root=Path("/tmp/test"),
            context_limit=1_000_000,
            keep_recent_tool_results=1,
        )
        msgs = [
            Message(role="tool", content="x" * 200),  # old
            Message(role="tool", content="y" * 200),  # recent
        ]
        result = pipeline.compact(msgs)
        assert result[0].content == "[Earlier tool result compacted. Re-run if needed.]"

    def test_applies_snip_compact(self):
        llm = MagicMock()
        pipeline = CompactionPipeline(
            llm=llm, root=Path("/tmp/test"),
            context_limit=1_000_000,
        )
        msgs = [Message(role="user", content=f"msg {i}") for i in range(100)]
        # snip_compact 默认 max_messages=50
        result = pipeline.snip_compact(msgs, max_messages=20)
        assert len(result) < 100

    def test_triggers_llm_compaction_when_over_limit(self, tmp_path):
        llm = MagicMock()
        llm.complete.return_value = LLMResponse(text="Summarized conversation.")
        pipeline = CompactionPipeline(
            llm=llm, root=tmp_path,
            context_limit=100,  # very low limit to force L4
        )
        msgs = [Message(role="user", content="x" * 500)]
        result = pipeline.compact(msgs)
        # Should trigger compact_history → single [Compacted] message
        assert len(result) == 1
        assert "[Compacted]" in result[0].content
        assert "Summarized conversation." in result[0].content
        llm.complete.assert_called_once()

    def test_writes_transcript_before_llm_compaction(self, tmp_path):
        llm = MagicMock()
        llm.complete.return_value = LLMResponse(text="summary")
        pipeline = CompactionPipeline(
            llm=llm, root=tmp_path,
            context_limit=100,
        )
        msgs = [Message(role="user", content="x" * 500)]
        pipeline.compact(msgs)
        # Transcript file should exist
        transcript_dir = tmp_path / ".harness" / "transcripts"
        assert transcript_dir.exists()
        files = list(transcript_dir.glob("*.jsonl"))
        assert len(files) >= 1
        # Verify content
        lines = files[0].read_text().strip().splitlines()
        assert len(lines) == 1
        entry = json.loads(lines[0])
        assert entry["role"] == "user"
