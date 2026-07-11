import threading
import time
from pathlib import Path

import pytest

from code_agent_harness.agents import AgentResult, AgentSpec, AgentSupervisor
from code_agent_harness.runtime.execution_scope import ExecutionScope


def _scope(tmp_path: Path) -> ExecutionScope:
    return ExecutionScope("s", "parent", tmp_path, frozenset({"read", "write"}), 10, 20)


def test_subagent_has_reduced_scope_and_summary_only(tmp_path: Path) -> None:
    supervisor = AgentSupervisor()

    def runner(scope: ExecutionScope, prompt: str) -> AgentResult:
        assert scope.parent_agent_id == "parent"
        assert scope.capabilities == frozenset({"read"})
        return AgentResult("completed", f"summary:{prompt}")

    handle = supervisor.spawn(_scope(tmp_path), AgentSpec("inspect", frozenset({"read"})), runner)
    result = supervisor.wait(handle)
    supervisor.close()

    assert result.summary == "summary:inspect"


def test_subagent_cannot_expand_scope_or_recurse(tmp_path: Path) -> None:
    supervisor = AgentSupervisor(max_depth=1)
    runner = lambda scope, prompt: AgentResult("completed", prompt)

    with pytest.raises(PermissionError):
        supervisor.spawn(_scope(tmp_path), AgentSpec("bad", frozenset({"network"})), runner)
    with pytest.raises(ValueError, match="depth"):
        supervisor.spawn(
            _scope(tmp_path), AgentSpec("deep", frozenset({"read"}), depth=2), runner
        )
    supervisor.close()


def test_parent_cancel_propagates_and_completed_handle_is_reclaimed(tmp_path: Path) -> None:
    supervisor = AgentSupervisor(max_children=1, max_depth=1)
    parent = _scope(tmp_path)
    stopped = threading.Event()

    def runner(scope: ExecutionScope, prompt: str) -> AgentResult:
        del prompt
        while not scope.cancellation.cancelled:
            time.sleep(0.005)
        stopped.set()
        return AgentResult("cancelled", "stopped")

    handle = supervisor.spawn(parent, AgentSpec("wait", frozenset({"read"})), runner)
    parent.cancellation.cancel()
    assert stopped.wait(1)
    assert supervisor.wait(handle, timeout=1).status == "cancelled"

    second = supervisor.spawn(
        _scope(tmp_path), AgentSpec("next", frozenset({"read"})),
        lambda scope, prompt: AgentResult("ok", prompt),
    )
    assert supervisor.wait(second, timeout=1).status == "ok"
    assert supervisor.close(timeout=1)


def test_close_is_bounded_for_non_cooperative_runner(tmp_path: Path) -> None:
    supervisor = AgentSupervisor(max_children=1, max_depth=1)
    release = threading.Event()
    supervisor.spawn(
        _scope(tmp_path), AgentSpec("block", frozenset({"read"})),
        lambda scope, prompt: (release.wait(2), AgentResult("ok", prompt))[1],
    )

    started = time.monotonic()
    assert supervisor.close(timeout=0.05) is False
    assert time.monotonic() - started < 0.5
    release.set()
