from pathlib import Path

import pytest

from code_agent_harness.context.manager import ContextManager
from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.llm.base import LLMResponse, ToolCall
from code_agent_harness.llm.fake_client import FakeLLMClient
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.persistence.transcript import TranscriptStore
from code_agent_harness.runtime.cancellation import CancellationError
from code_agent_harness.runtime.execution_scope import ExecutionScope
from code_agent_harness.runtime.loop import AgentLoop
from code_agent_harness.runtime.models import StopReason
from code_agent_harness.runtime.session import AgentSession
from code_agent_harness.tools.base import ToolContext
from code_agent_harness.tools.builtin import register_builtin_tools
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def _real_loop(tmp_path: Path, responses: list[LLMResponse], scope: ExecutionScope) -> AgentLoop:
    registry = ToolRegistry()
    registry.register_many(register_builtin_tools())
    hooks = HookManager()
    session = AgentSession(scope.session_id)
    transcript = TranscriptStore(tmp_path, session.id)
    dispatcher = ToolDispatcher(
        registry,
        ToolContext(LocalEnvironment(tmp_path)),
        PolicyEngine(tmp_path, default_write="allow"),
        hooks,
        transcript,
    )
    return AgentLoop(
        FakeLLMClient(responses), ContextManager(tmp_path, "fake"), dispatcher,
        registry, hooks, transcript, session=session, max_turns=10, scope=scope,
    )


def test_agent_loop_write_call_is_denied_by_read_only_scope(tmp_path: Path) -> None:
    scope = ExecutionScope("s", "root", tmp_path, frozenset({"read"}), 3, 2)
    loop = _real_loop(
        tmp_path,
        [
            LLMResponse(tool_calls=[ToolCall("c1", "write_file", {
                "path": "denied.txt", "content": "bad",
            })], stop_reason="tool_use"),
            LLMResponse(text="done", stop_reason="end_turn"),
        ],
        scope,
    )

    loop.run_turn("write")

    assert not (tmp_path / "denied.txt").exists()
    assert any("Scope does not allow" in message.content for message in loop.session.messages)


def test_scope_budgets_accumulate_across_run_turn_calls(tmp_path: Path) -> None:
    scope = ExecutionScope("s", "root", tmp_path, frozenset({"read"}), 2, 1)
    loop = _real_loop(
        tmp_path,
        [
            LLMResponse(tool_calls=[ToolCall("c1", "list_files", {})], stop_reason="tool_use"),
            LLMResponse(text="first", stop_reason="end_turn"),
            LLMResponse(text="must not run", stop_reason="end_turn"),
        ],
        scope,
    )

    assert loop.run_turn("one").text == "first"
    second = loop.run_turn("two")

    assert second.reason is StopReason.TURN_BUDGET
    assert scope.turns_used == 2
    assert scope.tool_calls_used == 1
    assert len(loop.llm.requests) == 2


def test_mcp_effect_uses_same_scope_boundary(tmp_path: Path) -> None:
    scope = ExecutionScope("s", "root", tmp_path, frozenset({"read"}), 2, 1)
    loop = _real_loop(tmp_path, [], scope)

    result = loop.dispatcher.dispatch("mcp_connect", {"server": "mock"}, scope)

    assert not result.ok
    assert result.metadata["effect"] == "external"


def test_cancelled_scope_blocks_new_write_and_shell_side_effects(tmp_path: Path) -> None:
    scope = ExecutionScope(
        "s", "root", tmp_path, frozenset({"read", "write", "process"}), 2, 2
    )
    loop = _real_loop(tmp_path, [], scope)
    scope.cancellation.cancel()

    with pytest.raises(CancellationError):
        loop.dispatcher.dispatch(
            "write_file", {"path": "late.txt", "content": "bad"}, scope
        )
    with pytest.raises(CancellationError):
        loop.dispatcher.dispatch("run_shell", {"command": "touch shell.txt"}, scope)
    assert not (tmp_path / "late.txt").exists()
    assert not (tmp_path / "shell.txt").exists()
