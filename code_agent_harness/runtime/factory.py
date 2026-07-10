from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from code_agent_harness.runtime.loop import AgentLoop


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

    def health(self) -> dict[str, str]:
        return {name: ("enabled" if name in self.services else "disabled")
                for name in vars(self.features)}

    def get(self, name: str) -> object:
        return self.services[name]


class HarnessFactory:
    def build(self, root: Path, features: FeatureSet | None = None) -> Harness:
        features = features or FeatureSet()
        features.validate()
        from code_agent_harness.cli import build_loop

        loop = build_loop(root)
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
            from code_agent_harness.mcp.registry import MCPRegistry
            from code_agent_harness.tools.registry import ToolRegistry
            services["mcp"] = MCPManager(MCPRegistry(), ToolRegistry())
        if features.worktrees:
            from code_agent_harness.environment.worktree import WorktreeManager
            from code_agent_harness.persistence.worktree_store import WorktreeStore
            services["worktrees"] = WorktreeManager(
                root, root / ".harness" / "worktrees", WorktreeStore(root)
            )
        if features.teams:
            from code_agent_harness.teams.coordinator import TeamCoordinator
            from code_agent_harness.teams.mailbox import Mailbox
            services["teams"] = TeamCoordinator(Mailbox(root), "lead")
        if features.autonomy:
            from code_agent_harness.agents.worker import AutonomousWorker
            from code_agent_harness.tasks.store import TaskStore
            services["autonomy"] = AutonomousWorker(
                "harness-worker", TaskStore(root), lambda task: "completed"
            )
        return Harness(loop, features, services)
