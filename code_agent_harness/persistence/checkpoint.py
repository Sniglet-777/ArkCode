from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from code_agent_harness.llm.models import Message
from code_agent_harness.persistence.json_store import JsonStore
from code_agent_harness.runtime.session import AgentSession


class CheckpointStore:
    SCHEMA_VERSION = 1

    def __init__(self, root: Path) -> None:
        self.store = JsonStore(root / ".harness" / "checkpoints")

    def save(
        self,
        session: AgentSession,
        *,
        model: str,
        recovery: dict[str, Any] | None = None,
        active_refs: dict[str, list[str]] | None = None,
        registry_generation: int = 0,
    ) -> None:
        self.store.write(
            session.id,
            {
                "schema_version": self.SCHEMA_VERSION,
                "session_id": session.id,
                "saved_at": time.time(),
                "model": model,
                "messages": [
                    {
                        "role": message.role,
                        "content": message.content,
                        "blocks": message.raw_content_blocks,
                    }
                    for message in session.messages
                ],
                "recovery": recovery or {},
                "active_refs": active_refs or {},
                "registry_generation": registry_generation,
            },
        )

    def load(self, session_id: str) -> tuple[AgentSession, dict[str, Any]]:
        record = self.store.read(session_id)
        if record.get("schema_version") != self.SCHEMA_VERSION:
            raise ValueError("Unsupported checkpoint schema version.")
        raw_messages = record.get("messages", [])
        messages = [
            Message(
                role=item["role"],
                content=item["content"],
                raw_content_blocks=item.get("blocks", []),
            )
            for item in raw_messages
        ]
        return AgentSession(session_id, messages), record
