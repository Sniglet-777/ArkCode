from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from pathlib import Path

from code_agent_harness.persistence.json_store import JsonStore


@dataclass(frozen=True)
class TodoItem:
    content: str
    status: str
    owner: str
    updated_at: float


class TodoStore:
    def __init__(self, root: Path) -> None:
        self.store = JsonStore(root / ".harness" / "todos")

    def replace(
        self, session_id: str, owner: str, items: list[dict[str, str]]
    ) -> list[TodoItem]:
        normalized = [
            TodoItem(item["content"][:500], item["status"], owner, time.time())
            for item in items[:100]
        ]
        self.store.write(
            f"{session_id}-{owner}",
            {"schema_version": 1, "items": [asdict(item) for item in normalized]},
        )
        return normalized

    def list(self, session_id: str, owner: str) -> list[TodoItem]:
        try:
            record = self.store.read(f"{session_id}-{owner}")
        except FileNotFoundError:
            return []
        return [TodoItem(**item) for item in record.get("items", [])]
