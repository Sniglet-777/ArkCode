from pathlib import Path

import pytest

from code_agent_harness.teams import Mailbox, TeamCoordinator


def test_message_survives_receive_until_ack_and_restart(tmp_path: Path) -> None:
    mailbox = Mailbox(tmp_path)
    message = mailbox.send("lead", "worker", "task", {"x": 1})

    assert Mailbox(tmp_path).receive("worker")[0].id == message.id
    Mailbox(tmp_path).ack(message.id, "worker")
    assert Mailbox(tmp_path).receive("worker") == []


def test_writer_requires_worktree(tmp_path: Path) -> None:
    coordinator = TeamCoordinator(Mailbox(tmp_path))
    with pytest.raises(PermissionError, match="worktree"):
        coordinator.add_member("writer", frozenset({"write"}))
    assert coordinator.add_member("writer", frozenset({"write"}), "wt1").worktree_id == "wt1"
