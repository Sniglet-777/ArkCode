"""AgentLoop 集成测试。

验证三大 P0 系统在 loop 中的协同工作：
1. AnthropicClient 消息格式往返
2. RecoveryState 错误恢复
3. CompactionPipeline 上下文压缩
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from code_agent_harness.background.manager import BackgroundJobManager
from code_agent_harness.context.manager import ContextManager
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.hooks.payloads import HookResult, HookType
from code_agent_harness.llm.base import LLMResponse, Message, ToolCall
from code_agent_harness.llm.fake_client import FakeLLMClient
from code_agent_harness.persistence.transcript import TranscriptStore
from code_agent_harness.runtime.errors import RecoveryConfig, RecoveryState
from code_agent_harness.runtime.loop import AgentLoop
from code_agent_harness.runtime.session import AgentSession
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def _build_test_loop(
    responses: list[LLMResponse],
    tmp_path: Path,
    max_turns: int = 10,
    recovery_config: RecoveryConfig | None = None,
) -> AgentLoop:
    """构造测试用 AgentLoop。"""
    llm = FakeLLMClient(responses)
    session = AgentSession()
    transcript = TranscriptStore(tmp_path, session.id)
    registry = ToolRegistry()
    hooks = HookManager()

    # 注册一个简单的 hook
    hooks.register(HookType.STOP, "*", lambda payload: HookResult(allow=True))

    context = ContextManager(
        tmp_path, "test-model",
        context_limit=1_000_000,  # 不触发 compaction
    )
    dispatcher = MagicMock(spec=ToolDispatcher)
    dispatcher.dispatch.return_value = MagicMock(ok=True, content="tool output", metadata={})

    return AgentLoop(
        llm=llm,
        context=context,
        dispatcher=dispatcher,
        registry=registry,
        hooks=hooks,
        transcript=transcript,
        session=session,
        max_turns=max_turns,
        recovery_config=recovery_config or RecoveryConfig(max_retries=1, base_delay_ms=1),
        default_max_tokens=8_000,
    )


class TestLoopTextResponse:
    def test_simple_text_response(self, tmp_path):
        """LLM 返回纯文本 → 直接返回结果。"""
        loop = _build_test_loop(
            [LLMResponse(text="Hello!", stop_reason="end_turn")],
            tmp_path,
        )
        result = loop.run_turn("hi")
        assert result.text == "Hello!"
        assert result.stopped is True
        assert result.turns == 1

    def test_session_stores_raw_content_blocks(self, tmp_path):
        """assistant 消息应保留 raw_content_blocks。"""
        loop = _build_test_loop(
            [LLMResponse(
                text="Let me check.",
                tool_calls=[ToolCall(id="tu_1", name="bash", input={"command": "ls"})],
                stop_reason="tool_use",
                raw_content_blocks=[
                    {"type": "text", "text": "Let me check."},
                    {"type": "tool_use", "id": "tu_1", "name": "bash", "input": {"command": "ls"}},
                ],
            ), LLMResponse(text="Done!", stop_reason="end_turn")],
            tmp_path,
        )
        result = loop.run_turn("list files")
        # 第一条消息是 user
        assert loop.session.messages[0].role == "user"
        # 第二条是 assistant (with tool_use)
        assistant_msg = loop.session.messages[1]
        assert assistant_msg.role == "assistant"
        assert len(assistant_msg.raw_content_blocks) == 2
        assert assistant_msg.raw_content_blocks[0]["type"] == "text"
        assert assistant_msg.raw_content_blocks[1]["type"] == "tool_use"
        # 第三条是 tool result
        tool_msg = loop.session.messages[2]
        assert tool_msg.role == "tool"
        assert tool_msg.raw_content_blocks[0]["type"] == "tool_result"
        assert tool_msg.raw_content_blocks[0]["tool_use_id"] == "tu_1"


class TestLoopToolCalls:
    def test_tool_call_round_trip(self, tmp_path):
        """LLM 发起 tool_call → 执行 → 返回 tool_result → LLM 最终回复。"""
        loop = _build_test_loop(
            [
                LLMResponse(
                    text="Running...",
                    tool_calls=[ToolCall(id="tu_1", name="bash", input={"command": "ls"})],
                    stop_reason="tool_use",
                    raw_content_blocks=[
                        {"type": "text", "text": "Running..."},
                        {"type": "tool_use", "id": "tu_1", "name": "bash", "input": {"command": "ls"}},
                    ],
                ),
                LLMResponse(text="All done.", stop_reason="end_turn"),
            ],
            tmp_path,
        )
        result = loop.run_turn("list files")
        assert result.text == "All done."
        assert result.stopped is True
        # dispatcher 应被调用一次
        loop.dispatcher.dispatch.assert_called_once_with(
            "bash", {"command": "ls"}, loop.scope
        )

    def test_multiple_tool_calls(self, tmp_path):
        """LLM 发起多个 tool_calls。"""
        loop = _build_test_loop(
            [
                LLMResponse(
                    text="Checking...",
                    tool_calls=[
                        ToolCall(id="tu_1", name="bash", input={"command": "ls"}),
                        ToolCall(id="tu_2", name="read_file", input={"path": "a.py"}),
                    ],
                    stop_reason="tool_use",
                    raw_content_blocks=[
                        {"type": "text", "text": "Checking..."},
                        {"type": "tool_use", "id": "tu_1", "name": "bash", "input": {"command": "ls"}},
                        {"type": "tool_use", "id": "tu_2", "name": "read_file", "input": {"path": "a.py"}},
                    ],
                ),
                LLMResponse(text="Done.", stop_reason="end_turn"),
            ],
            tmp_path,
        )
        result = loop.run_turn("check files")
        assert result.text == "Done."
        assert loop.dispatcher.dispatch.call_count == 2


class TestLoopMaxTokensRecovery:
    def test_max_tokens_escalation(self, tmp_path):
        """第一次 max_tokens → 升级 max_tokens 并重试。"""
        loop = _build_test_loop(
            [
                LLMResponse(text="partial...", stop_reason="max_tokens", raw_content_blocks=[
                    {"type": "text", "text": "partial..."},
                ]),
                LLMResponse(text="complete!", stop_reason="end_turn"),
            ],
            tmp_path,
        )
        result = loop.run_turn("do something")
        assert result.text == "complete!"
        # 第二次调用应使用升级后的 max_tokens
        assert len(loop.llm.requests) == 2
        assert loop.llm.requests[1].max_tokens == 16_000  # escalated

    def test_max_tokens_continuation(self, tmp_path):
        """max_tokens 已升级 → 追加 continuation prompt。"""
        config = RecoveryConfig(max_retries=2, base_delay_ms=1, escalated_max_tokens=16_000)
        loop = _build_test_loop(
            [
                LLMResponse(text="partial1", stop_reason="max_tokens", raw_content_blocks=[
                    {"type": "text", "text": "partial1"},
                ]),
                LLMResponse(text="partial2", stop_reason="max_tokens", raw_content_blocks=[
                    {"type": "text", "text": "partial2"},
                ]),
                LLMResponse(text="done", stop_reason="end_turn"),
            ],
            tmp_path,
            recovery_config=config,
        )
        result = loop.run_turn("task")
        # 应该在 continuation 后完成
        assert result.text == "done"


class TestLoopPromptTooLong:
    def test_reactive_compact_on_prompt_too_long(self, tmp_path):
        """prompt-too-long → reactive compact → 重试。"""
        call_count = 0

        class FailingThenSuccessClient:
            def __init__(self):
                self.requests = []

            def complete(self, request):
                self.requests.append(request)
                nonlocal call_count
                call_count += 1
                if call_count == 1:
                    raise Exception("prompt is too long for the model")
                return LLMResponse(text="recovered!", stop_reason="end_turn")

        llm = FailingThenSuccessClient()
        session = AgentSession()
        # 预填充多条消息，使 reactive_compact 有内容可压缩
        for i in range(20):
            session.messages.append(Message(role="user", content=f"message {i}"))
            session.messages.append(Message(role="assistant", content=f"response {i}"))
        transcript = TranscriptStore(tmp_path, session.id)
        registry = ToolRegistry()
        hooks = HookManager()
        # 必须传入 llm 才能创建 CompactionPipeline
        context = ContextManager(tmp_path, "test-model", llm=llm, context_limit=1_000_000)
        dispatcher = MagicMock(spec=ToolDispatcher)

        loop = AgentLoop(
            llm=llm,
            context=context,
            dispatcher=dispatcher,
            registry=registry,
            hooks=hooks,
            transcript=transcript,
            session=session,
            recovery_config=RecoveryConfig(max_retries=1, base_delay_ms=1),
        )
        result = loop.run_turn("long conversation")
        assert result.text == "recovered!"
        # 第一次请求失败后，消息被 reactive_compact 压缩
        first_msg_count = len(llm.requests[0].messages)
        second_msg_count = len(llm.requests[1].messages)
        assert second_msg_count < first_msg_count  # compacted


class TestLoopErrorRecovery:
    def test_rate_limit_retry(self, tmp_path):
        """429 → 重试 → 成功。"""
        call_count = 0

        class RateLimitThenSuccessClient:
            def __init__(self):
                self.requests = []

            def complete(self, request):
                self.requests.append(request)
                nonlocal call_count
                call_count += 1
                if call_count == 1:
                    raise Exception("429 rate limit")
                return LLMResponse(text="ok", stop_reason="end_turn")

        llm = RateLimitThenSuccessClient()
        session = AgentSession()
        transcript = TranscriptStore(tmp_path, session.id)
        registry = ToolRegistry()
        hooks = HookManager()
        context = ContextManager(tmp_path, "test-model", llm=llm)
        dispatcher = MagicMock(spec=ToolDispatcher)

        loop = AgentLoop(
            llm=llm,
            context=context,
            dispatcher=dispatcher,
            registry=registry,
            hooks=hooks,
            transcript=transcript,
            session=session,
            recovery_config=RecoveryConfig(max_retries=2, base_delay_ms=1),
        )
        result = loop.run_turn("test")
        assert result.text == "ok"
        assert call_count == 2
