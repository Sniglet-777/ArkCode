from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from code_agent_harness.runtime.bounded import ExecutionCloseReport
from code_agent_harness.runtime.loop import AgentLoop
from code_agent_harness.runtime.services import HarnessServices


@dataclass(frozen=True)
class FeatureSet:
    agents: bool = False
    skills: bool = False
    scheduler: bool = False
    mcp: bool = False
    worktrees: bool = False
    teams: bool = False
    autonomy: bool = False

    def validate(self) -> None:
        if self.teams and not (self.agents and self.worktrees):
            raise ValueError("teams require agents and worktrees")
        if self.autonomy and not (self.teams and self.worktrees):
            raise ValueError("autonomy requires teams and worktrees")


@dataclass
class Harness:
    loop: AgentLoop
    features: FeatureSet
    services: dict[str, object]
    dependencies: HarnessServices

    def health(self) -> dict[str, object]:
        health: dict[str, object] = {}
        for name, enabled in vars(self.features).items():
            if not enabled:
                health[name] = "disabled"
                continue
            service = self.services.get(name)
            health[name] = (
                "enabled"
                if service is not None and self._wired(name, service)
                else "error"
            )
        health["executions"] = self.dependencies.executions.health()
        return health

    def close(self, timeout: float = 2) -> ExecutionCloseReport:
        """Bounded shutdown report for tracked cooperative executions."""
        return self.dependencies.executions.close(timeout)

    def _wired(self, name: str, service: object) -> bool:
        if name == "mcp":
            return (
                getattr(service, "tools", None) is self.dependencies.tool_registry
                and getattr(service, "registry", None) is self.dependencies.mcp_registry
            )
        if name == "worktrees":
            return (
                getattr(service, "store", None) is self.dependencies.worktree_store
                and getattr(service, "tasks", None) is self.dependencies.tasks
            )
        if name == "teams":
            return getattr(service, "worktrees", None) is self.dependencies.worktree_store
        if name == "autonomy":
            return getattr(service, "tasks", None) is self.dependencies.tasks
        return True

    def get(self, name: str) -> object:
        return self.services[name]


class HarnessFactory:
    def build(self, root: Path, features: FeatureSet | None = None) -> Harness:
        features = features or FeatureSet()
        features.validate()
        from code_agent_harness.cli import build_loop, build_services

        dependencies = build_services(root)
        loop = build_loop(root, dependencies)
        services: dict[str, object] = {}
        if features.agents:
            from code_agent_harness.agents import AgentSupervisor
            services["agents"] = AgentSupervisor()
        if features.skills:
            from code_agent_harness.skills.registry import SkillRegistry
            services["skills"] = SkillRegistry([root / ".harness" / "skills"])
        if features.scheduler:
            from code_agent_harness.scheduler.clock import SystemClock
            from code_agent_harness.scheduler.engine import SchedulerEngine
            from code_agent_harness.scheduler.store import ScheduleStore
            services["scheduler"] = SchedulerEngine(ScheduleStore(root), SystemClock())
        if features.mcp:
            from code_agent_harness.mcp.manager import MCPManager
            services["mcp"] = MCPManager(
                dependencies.mcp_registry, dependencies.tool_registry
            )
        if features.worktrees:
            from code_agent_harness.environment.worktree import WorktreeManager
            services["worktrees"] = WorktreeManager(
                root,
                root / ".harness" / "worktrees",
                dependencies.worktree_store,
                dependencies.tasks,
            )
        if features.teams:
            from code_agent_harness.teams.coordinator import TeamCoordinator
            from code_agent_harness.teams.mailbox import Mailbox
            services["teams"] = TeamCoordinator(
                Mailbox(root), "lead", dependencies.worktree_store
            )
        if features.autonomy:
            from code_agent_harness.agents.worker import AutonomousWorker
            services["autonomy"] = AutonomousWorker(
                "harness-worker", dependencies.tasks, lambda task, scope: "completed"
            )
        return Harness(loop, features, services, dependencies)
