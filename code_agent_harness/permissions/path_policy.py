from __future__ import annotations

from pathlib import Path

from code_agent_harness.permissions.decisions import Decision, PolicyDecision


class PathPolicy:
    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    def check(self, path: str, *, write: bool) -> PolicyDecision:
        if "\\" in path:
            return PolicyDecision(
                Decision.DENY,
                "Backslash path separators are not accepted; use workspace-relative POSIX paths.",
                "high",
            )
        target = (self.workspace / path).resolve()
        if target != self.workspace and self.workspace not in target.parents:
            return PolicyDecision(Decision.DENY, f"Path escapes workspace: {path}", "high")
        if ".git" in target.parts and write:
            return PolicyDecision(Decision.DENY, "Writing inside .git is blocked.", "high")
        if target.name == ".env":
            return PolicyDecision(Decision.DENY, "Reading full .env files is blocked.", "medium")
        return PolicyDecision(Decision.ALLOW, "Path allowed.")
