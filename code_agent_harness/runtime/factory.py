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

    def health(self) -> dict[str, str]:
        return {
            name: "enabled" if enabled else "disabled"
            for name, enabled in vars(self.features).items()
        }


class HarnessFactory:
    def build(self, root: Path, features: FeatureSet | None = None) -> Harness:
        features = features or FeatureSet()
        features.validate()
        from code_agent_harness.cli import build_loop

        return Harness(build_loop(root), features)
