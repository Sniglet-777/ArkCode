from __future__ import annotations

import inspect
import threading
import time
from pathlib import Path

import pytest

from code_agent_harness.bootstrap import HarnessFactory
from code_agent_harness.cli import build_loop
from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.llm.base import LLMResponse, ToolCall
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.runtime import bounded
from code_agent_harness.runtime.bounded import (
    ActiveExecutionLimitError,
    BoundedExecutionManager,
    run_bounded,
)
from code_agent_harness.runtime.execution_scope import ExecutionScope, ScopeInactiveError
from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def _scope(tmp_path: Path, timeout: float = 0.02) -> ExecutionScope:
    return ExecutionScope(
        "session", "agent", tmp_path,
        frozenset({"read", "write", "network"}), 2, 2,
        deadline=time.monotonic() + timeout,
    )


def _wait_until(predicate, timeout: float = 1) -> None:
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        time.sleep(0.005)
    assert predicate()


def test_timeout_retains_cooperative_execution_until_real_exit(tmp_path: Path) -> None:
    manager = BoundedExecutionManager()
    started = threading.Event()
    release = threading.Event()

    def operation() -> str:
        started.set()
        release.wait()
        return "late"

    try:
        with pytest.raises(ScopeInactiveError):
            run_bounded(operation, _scope(tmp_path), manager=manager, kind="blocking-read")
        assert started.is_set()
        active = manager.active()
        assert len(active) == 1
        assert active[0].alive and active[0].state == "cancelling"
        assert manager.health()["cancelling"] == 1
    finally:
        release.set()
    _wait_until(lambda: not manager.active())
    completed = manager.history()[-1]
    assert completed.state == "completed" and completed.discarded and not completed.alive


def test_repeated_timeout_enforces_active_limit(tmp_path: Path) -> None:
    manager = BoundedExecutionManager(max_active=2)
    releases = [threading.Event(), threading.Event()]
    try:
        for index, release in enumerate(releases):
            with pytest.raises(ScopeInactiveError):
                run_bounded(
                    release.wait,
                    _scope(tmp_path),
                    manager=manager,
                    kind=f"blocked-{index}",
                )
        with pytest.raises(ActiveExecutionLimitError):
            run_bounded(
                lambda: None,
                _scope(tmp_path, timeout=1),
                manager=manager,
                kind="rejected",
            )
        assert manager.health()["active"] == 2
    finally:
        for release in releases:
            release.set()
    _wait_until(lambda: not manager.active())


def test_close_is_bounded_and_reports_uncooperative_execution(tmp_path: Path) -> None:
    manager = BoundedExecutionManager()
    release = threading.Event()
    with pytest.raises(ScopeInactiveError):
        run_bounded(release.wait, _scope(tmp_path), manager=manager, kind="close-test")

    started = time.monotonic()
    report = manager.close(timeout=0.01)
    assert time.monotonic() - started < 0.5
    assert not report.clean and len(report.active_execution_ids) == 1
    assert manager.health()["stuck"] == 1

    release.set()
    _wait_until(lambda: not manager.active())
    assert manager.close(timeout=0.01).clean


class _BlockingLLM:
    def __init__(self, started: threading.Event, release: threading.Event) -> None:
        self.started = started
        self.release = release

    def complete(self, request):
        del request
        self.started.set()
        self.release.wait()
        return LLMResponse(
            text="late",
            tool_calls=[ToolCall("late-call", "write_file", {
                "path": "late.txt", "content": "must not run",
            })],
            stop_reason="tool_use",
        )


def test_late_llm_response_is_discarded_without_runtime_mutation(tmp_path: Path) -> None:
    loop = build_loop(tmp_path)
    started = threading.Event()
    release = threading.Event()
    loop.llm = _BlockingLLM(started, release)
    loop.scope.deadline = time.monotonic() + 0.02
    try:
        result = loop.run_turn("block")
        message_count = len(loop.session.messages)
        assert result.reason.value == "deadline"
        assert started.is_set() and loop.execution_manager.health()["active"] == 1
        assert not (tmp_path / "late.txt").exists()
    finally:
        release.set()
    _wait_until(lambda: not loop.execution_manager.active())
    assert len(loop.session.messages) == message_count
    assert not (tmp_path / "late.txt").exists()
    transcript = loop.transcript.path.read_text(encoding="utf-8")
    assert "late-call" not in transcript


class _BlockingWriteTool:
    name = "blocking_write"
    description = "Block before returning a write result."
    input_schema = {"type": "object", "properties": {}}
    effect = ToolEffect.WRITE

    def __init__(self, started: threading.Event, release: threading.Event) -> None:
        self.started = started
        self.release = release

    def run(self, tool_input, ctx):
        del tool_input, ctx
        self.started.set()
        self.release.wait()
        return ToolResult(True, "late write")


class _HardWriteTool(_BlockingWriteTool):
    name = "hard_write"
    requires_hard_deadline = True


def _dispatcher(tmp_path: Path, tool, manager: BoundedExecutionManager) -> ToolDispatcher:
    registry = ToolRegistry()
    registry.register(tool)
    return ToolDispatcher(
        registry,
        ToolContext(LocalEnvironment(tmp_path)),
        PolicyEngine(tmp_path, default_write="allow"),
        HookManager(),
        execution_manager=manager,
    )


def test_blocking_side_effect_remains_tracked_after_timeout(tmp_path: Path) -> None:
    manager = BoundedExecutionManager()
    started = threading.Event()
    release = threading.Event()
    dispatcher = _dispatcher(tmp_path, _BlockingWriteTool(started, release), manager)
    try:
        with pytest.raises(ScopeInactiveError):
            dispatcher.dispatch("blocking_write", {}, _scope(tmp_path))
        active = manager.active()
        assert started.is_set() and len(active) == 1
        assert active[0].effect == "write" and active[0].state == "cancelling"
    finally:
        release.set()
    _wait_until(lambda: not manager.active())


def test_hard_deadline_tool_fails_closed_without_starting(tmp_path: Path) -> None:
    manager = BoundedExecutionManager()
    started = threading.Event()
    tool = _HardWriteTool(started, threading.Event())
    result = _dispatcher(tmp_path, tool, manager).dispatch(
        tool.name, {}, _scope(tmp_path, timeout=1)
    )

    assert not result.ok
    assert result.metadata["error_code"] == "hard_execution_adapter_unavailable"
    assert not started.is_set() and manager.health()["active"] == 0


def test_factory_shares_execution_registry_and_reports_adapter_status(tmp_path: Path) -> None:
    harness = HarnessFactory().build(tmp_path)

    assert harness.loop.execution_manager is harness.loop.dispatcher.execution_manager
    assert harness.loop.execution_manager is harness.dependencies.executions
    health = harness.health()["executions"]
    assert isinstance(health, dict)
    assert health["cooperative_execution"] == "implemented"
    assert health["process_hard_runner"] == "adapter_unavailable"
    assert health["subprocess_hard_runner"] == "adapter_unavailable"
    assert health["container_hard_runner"] == "adapter_unavailable"
    assert harness.close(timeout=0.01).clean


def test_formal_bounded_execution_does_not_use_daemon_threads() -> None:
    source = inspect.getsource(bounded)
    assert "daemon=True" not in source
    assert "daemon=False" in source
