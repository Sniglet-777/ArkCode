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
