from pathlib import Path

from code_agent_harness.teams import Mailbox, TeamCoordinator


def test_write_members_require_distinct_worktree_bindings(tmp_path: Path) -> None:
    coordinator = TeamCoordinator(Mailbox(tmp_path))
    first = coordinator.add_member("one", frozenset({"write"}), "wt-one")
    second = coordinator.add_member("two", frozenset({"write"}), "wt-two")

    assert first.worktree_id != second.worktree_id
    message_id = coordinator.send("lead", "one", "start")
    assert coordinator.mailbox.receive("one")[0].id == message_id
