from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace

from code_agent_harness.llm.base import (
    LLMRequest,
    LLMResponse,
    Message,
    TextBlock,
    ToolCall,
    ToolResultBlock,
    ToolUseBlock,
)
from code_agent_harness.llm.openai_client import _messages_to_openai, _parse_response
from code_agent_harness.runtime.errors import RecoveryConfig
from code_agent_harness.runtime.execution_scope import ExecutionScope
from code_agent_harness.runtime.models import StopReason
from tests.test_loop_integration import _build_test_loop


def test_legacy_blocks_convert_to_internal_blocks() -> None:
    message = Message(
        role="assistant",
        content="calling",
        raw_content_blocks=[
            {"type": "text", "text": "calling"},
            {"type": "tool_use", "id": "c1", "name": "read_file", "input": {"path": "a"}},
        ],
    )

    assert isinstance(message.blocks[0], TextBlock)
    assert isinstance(message.blocks[1], ToolUseBlock)


def test_openai_tool_result_uses_tool_role() -> None:
    message = Message(
        role="tool",
        content="done",
        blocks=(ToolResultBlock("c1", "done"),),
    )

    assert _messages_to_openai([message]) == [
        {"role": "tool", "tool_call_id": "c1", "content": "done"}
    ]


def test_openai_tool_call_round_trip() -> None:
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(
                    content="check",
                    tool_calls=[
                        SimpleNamespace(
                            id="c1",
                            function=SimpleNamespace(
                                name="read_file", arguments='{"path": "README.md"}'
                            ),
                        )
                    ],
                ),
            )
        ]
    )

    parsed = _parse_response(response)

    assert parsed.tool_calls == [ToolCall("c1", "read_file", {"path": "README.md"})]
    assert isinstance(parsed.blocks[1], ToolUseBlock)


class OverloadedThenSuccessfulClient:
    def __init__(self) -> None:
        self.models: list[str] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.models.append(request.model)
        if len(self.models) == 1:
            raise RuntimeError("529 overloaded")
        return LLMResponse(text="recovered", stop_reason="end_turn")


def test_fallback_rebuilds_request_with_new_model(tmp_path: Path) -> None:
    loop = _build_test_loop(
        [],
        tmp_path,
        recovery_config=RecoveryConfig(
            max_retries=2,
            max_consecutive_529=1,
            base_delay_ms=1,
            fallback_model="fallback-model",
        ),
    )
    client = OverloadedThenSuccessfulClient()
    loop.llm = client

    result = loop.run_turn("hello")

    assert result.text == "recovered"
    assert client.models == ["test-model", "fallback-model"]


def _scope(tmp_path: Path, *, max_tool_calls: int = 5, deadline: float | None = None):
    return ExecutionScope(
        session_id="s",
        agent_id="a",
        workspace=tmp_path,
        capabilities=frozenset({"read"}),
        max_turns=3,
        max_tool_calls=max_tool_calls,
        deadline=deadline,
    )


def test_cancelled_scope_stops_before_llm(tmp_path: Path) -> None:
    loop = _build_test_loop([LLMResponse(text="unused")], tmp_path)
    loop.scope = _scope(tmp_path)
    loop.scope.cancellation.cancel()

    result = loop.run_turn("hello")

    assert result.reason is StopReason.CANCELLED
    assert not loop.llm.requests


def test_expired_scope_stops_before_llm(tmp_path: Path) -> None:
    loop = _build_test_loop([LLMResponse(text="unused")], tmp_path)
    loop.scope = _scope(tmp_path, deadline=time.monotonic() - 1)

    result = loop.run_turn("hello")

    assert result.reason is StopReason.DEADLINE
    assert not loop.llm.requests


def test_tool_call_budget_is_hard_limit(tmp_path: Path) -> None:
    loop = _build_test_loop(
        [
            LLMResponse(
                tool_calls=[ToolCall("c1", "one", {}), ToolCall("c2", "two", {})],
                stop_reason="tool_use",
            )
        ],
        tmp_path,
    )
    loop.scope = _scope(tmp_path, max_tool_calls=1)

    result = loop.run_turn("hello")

    assert result.reason is StopReason.TOOL_BUDGET
    assert loop.dispatcher.dispatch.call_count == 1
