from __future__ import annotations

from dataclasses import dataclass

from code_agent_harness.persistence.worktree_store import WorktreeStore
from code_agent_harness.teams.mailbox import Mailbox


@dataclass(frozen=True)
class TeamMember:
    name: str
    capabilities: frozenset[str]
    worktree_id: str | None
    state: str = "active"


class TeamCoordinator:
    def __init__(
        self, mailbox: Mailbox, lead: str = "lead", worktrees: WorktreeStore | None = None
    ) -> None:
        self.mailbox = mailbox
        self.lead = lead
        self.members: dict[str, TeamMember] = {}
        self.worktrees = worktrees

    def add_member(
        self, name: str, capabilities: frozenset[str], worktree_id: str | None = None
    ) -> TeamMember:
        if name in self.members or name == self.lead:
            raise ValueError("Duplicate team member identity.")
        if "write" in capabilities and worktree_id is None:
            raise PermissionError("Write-capable team members require a worktree.")
        if "write" in capabilities and self.worktrees is not None:
            try:
                record = self.worktrees.get(worktree_id or "")
            except (FileNotFoundError, OSError):
                raise PermissionError("Write-capable members require an active worktree.") from None
            if record.state != "active" or record.owner != name:
                raise PermissionError("Worktree is not active or is owned by another member.")
        member = TeamMember(name, capabilities, worktree_id)
        self.members[name] = member
        return member

    def send(self, sender: str, target: str, content: str) -> str:
        identities = {self.lead, *self.members}
        if sender not in identities or target not in identities:
            raise PermissionError("Unknown team identity.")
        return self.mailbox.send(sender, target, "message", {"content": content}).id
