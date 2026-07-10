from pathlib import Path

from code_agent_harness.agents import AgentResult, AgentSpec, AgentSupervisor
from code_agent_harness.runtime.execution_scope import ExecutionScope


def test_read_only_subagent_returns_evidence_without_child_history(tmp_path: Path) -> None:
    (tmp_path / "evidence.txt").write_text("fact", encoding="utf-8")
    parent = ExecutionScope("s", "parent", tmp_path, frozenset({"read"}), 5, 5)
    supervisor = AgentSupervisor()

    def runner(scope: ExecutionScope, prompt: str) -> AgentResult:
        assert prompt == "find evidence"
        return AgentResult("completed", (scope.workspace / "evidence.txt").read_text())

    handle = supervisor.spawn(parent, AgentSpec("find evidence", frozenset({"read"})), runner)
    result = supervisor.wait(handle)
    supervisor.close()

    assert result == AgentResult("completed", "fact")
