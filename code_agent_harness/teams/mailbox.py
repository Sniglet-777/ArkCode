from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from code_agent_harness.persistence.json_store import JsonStore


@dataclass(frozen=True)
class MailboxMessage:
    id: str
    sender: str
    target: str
    type: str
    payload: dict[str, Any]
    created_at: float
    request_id: str | None = None
    acked_at: float | None = None


class Mailbox:
    def __init__(self, root: Path) -> None:
        self.store = JsonStore(root / ".harness" / "mailbox")

    def send(
        self,
        sender: str,
        target: str,
        message_type: str,
        payload: dict[str, Any],
        request_id: str | None = None,
    ) -> MailboxMessage:
        message = MailboxMessage(
            f"message_{uuid.uuid4().hex}",
            sender,
            target,
            message_type,
            payload,
            time.time(),
            request_id,
        )
        self.store.write(message.id, asdict(message))
        return message

    def receive(self, target: str) -> list[MailboxMessage]:
        messages = [
            MailboxMessage(**item)
            for item in self.store.list_records()
            if item["target"] == target and item.get("acked_at") is None
        ]
        return sorted(messages, key=lambda item: (item.created_at, item.id))

    def ack(self, message_id: str, target: str) -> MailboxMessage:
        data = self.store.read(message_id)
        if data["target"] != target:
            raise PermissionError("Only the target may acknowledge a message.")
        if data.get("acked_at") is None:
            data["acked_at"] = time.time()
            self.store.write(message_id, data)
        return MailboxMessage(**data)
