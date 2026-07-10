from __future__ import annotations

from pathlib import Path

from code_agent_harness.llm.base import Message, TextBlock, ToolResultBlock
from code_agent_harness.persistence.checkpoint import CheckpointStore
from code_agent_harness.runtime.session import AgentSession


def test_checkpoint_restart_restores_provider_neutral_messages(tmp_path: Path) -> None:
    session = AgentSession(
        "session-resume",
        [
            Message("user", "goal", blocks=(TextBlock("goal"),)),
            Message("tool", "result", blocks=(ToolResultBlock("call-1", "result"),)),
        ],
    )
    store = CheckpointStore(tmp_path)
    store.save(
        session,
        model="fake-model",
        recovery={"attempt": 1},
        active_refs={"tasks": ["task-1"]},
        registry_generation=2,
    )

    restored, metadata = CheckpointStore(tmp_path).load(session.id)

    assert restored.id == session.id
    assert isinstance(restored.messages[0].blocks[0], TextBlock)
    assert isinstance(restored.messages[1].blocks[0], ToolResultBlock)
    assert metadata["model"] == "fake-model"
    assert metadata["active_refs"] == {"tasks": ["task-1"]}
    assert metadata["registry_generation"] == 2


def test_unknown_checkpoint_schema_fails_closed(tmp_path: Path) -> None:
    store = CheckpointStore(tmp_path)
    store.store.write("old", {"schema_version": 999})

    try:
        store.load("old")
    except ValueError as exc:
        assert "schema" in str(exc)
    else:
        raise AssertionError("unknown checkpoint schema should fail")
