import subprocess
import sys
from pathlib import Path

import pytest

from code_agent_harness.bootstrap import FeatureSet, HarnessFactory
from code_agent_harness.mcp.manager import StdioServerConfig
from code_agent_harness.permissions.approval import ApprovalResponse


class Approve:
    def request(self, request):
        return ApprovalResponse(request.id, request.scope_digest, True)


def _init_repo(root: Path) -> None:
    subprocess.run(["git", "-C", str(root), "init", "-b", "main"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "test"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "test@localhost"], check=True)
    (root / "base.txt").write_text("base", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "base.txt"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-m", "base"], check=True)


def test_minimal_factory_keeps_advanced_features_off(tmp_path: Path) -> None:
    harness = HarnessFactory().build(tmp_path)
    health = harness.health()
    assert all(health[name] == "disabled" for name in vars(harness.features))
    assert health["executions"]["cooperative_execution"] == "implemented"


def test_feature_dependencies_fail_closed() -> None:
    with pytest.raises(ValueError, match="teams require"):
        FeatureSet(teams=True).validate()
    with pytest.raises(ValueError, match="autonomy requires"):
        FeatureSet(autonomy=True, agents=True, worktrees=True).validate()


def test_valid_full_feature_set() -> None:
    FeatureSet(
        agents=True,
        skills=True,
        scheduler=True,
        mcp=True,
        worktrees=True,
        teams=True,
        autonomy=True,
    ).validate()


def test_factory_uses_one_dependency_graph_and_publishes_mcp(tmp_path: Path) -> None:
    harness = HarnessFactory().build(tmp_path, FeatureSet(mcp=True))
    manager = harness.get("mcp")
    server = Path(__file__).parent / "fixtures" / "mcp_stdio_server.py"

    manager.connect(StdioServerConfig("fake", (sys.executable, str(server))))
    harness.loop.dispatcher.approval_broker = Approve()
    result = harness.loop.dispatcher.dispatch(
        "mcp__fake__echo", {"text": "shared"}, harness.loop.scope
    )

    assert result.ok and result.content == "shared"
    assert manager.tools is harness.loop.registry
    assert manager.registry is harness.loop.dispatcher.context.mcp_registry
    manager.disconnect("fake")


def test_factory_shares_task_and_worktree_stores(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    features = FeatureSet(agents=True, worktrees=True, teams=True, autonomy=True)
    harness = HarnessFactory().build(tmp_path, features)
    task = harness.dependencies.tasks.create("edit", effects=frozenset({"write"}))
    worktrees = harness.get("worktrees")
    record = worktrees.create("worker", task.id, "writer")

    assert harness.dependencies.tasks.get(task.id).worktree_id == record.id
    worker = harness.get("autonomy")
    assert worker.tasks is harness.dependencies.tasks
    worker.start()
    # Factory's placeholder callback is cooperative and must not claim a hard
    # deadline for a write-capable autonomous task.
    assert worker.step() == "runner_mode_required"
    assert harness.dependencies.tasks.get(task.id).status == "blocked"
    assert harness.get("teams").worktrees is harness.dependencies.worktree_store
    with pytest.raises(PermissionError):
        harness.get("teams").add_member("fake", frozenset({"write"}), "missing")


def test_health_reports_real_wiring_failure(tmp_path: Path) -> None:
    harness = HarnessFactory().build(tmp_path, FeatureSet(mcp=True))
    assert harness.health()["mcp"] == "enabled"
    harness.get("mcp").tools = object()
    assert harness.health()["mcp"] == "error"
