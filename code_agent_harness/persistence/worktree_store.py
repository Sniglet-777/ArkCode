from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from pathlib import Path

from code_agent_harness.persistence.json_store import JsonStore


@dataclass
class WorktreeRecord:
    id: str
    name: str
    path: str
    branch: str
    task_id: str
    owner: str
    state: str
    base_commit: str
    lease_until: float | None = None
    error: str | None = None


class WorktreeStore:
    def __init__(self, root: Path) -> None:
        self.store = JsonStore(root / ".harness" / "worktrees")

    def save(self, record: WorktreeRecord) -> None:
        self.store.write(record.id, asdict(record))

    def get(self, record_id: str) -> WorktreeRecord:
        return WorktreeRecord(**self.store.read(record_id))

    def delete(self, record_id: str) -> None:
        self.store.path_for(record_id).unlink(missing_ok=True)

    def list(self) -> list[WorktreeRecord]:
        return [WorktreeRecord(**item) for item in self.store.list_records()]

    def lease(self, record_id: str, seconds: float) -> WorktreeRecord:
        record = self.get(record_id)
        record.lease_until = time.time() + seconds
        self.save(record)
        return record
