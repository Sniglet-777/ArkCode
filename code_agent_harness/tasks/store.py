from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path

from code_agent_harness.persistence.json_store import JsonStore
from code_agent_harness.tasks.models import Task, TaskStatus

_TASK_EFFECTS = frozenset({"read", "write", "process", "network", "external"})


class VersionConflict(RuntimeError):
    """Raised when a caller attempts to overwrite a newer task record."""


class TaskStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.store = JsonStore(root / ".harness" / "tasks")

    def create(
        self,
        title: str,
        description: str = "",
        blocked_by: list[str] | None = None,
        effects: frozenset[str] | None = None,
    ) -> Task:
        if effects is not None and not effects.issubset(_TASK_EFFECTS):
            raise ValueError("Task effects contain an unsupported value.")
        task = Task.create(title, description, blocked_by, effects)
        self.save(task)
        return task

    def save(self, task: Task) -> None:
        with self.store.locked():
            self._save_unlocked(task)

    def _save_unlocked(self, task: Task) -> None:
        current_version = 0
        if self.store.path_for(task.id).exists():
            current_version = int(self.store.read(task.id).get("version", 0))
        if current_version != task.version:
            raise VersionConflict(
                f"Task {task.id} version changed: expected {task.version}, got {current_version}."
            )
        task.updated_at = time.time()
        task.version = current_version + 1
        record = asdict(task)
        record["effects"] = sorted(task.effects)
        self.store.write(task.id, record)

    def get(self, task_id: str) -> Task:
        record = self.store.read(task_id)
        record["effects"] = frozenset(record.get("effects", ()))
        return Task(**record)

    def list(self) -> list[Task]:
        return [Task(**{**record, "effects": frozenset(record.get("effects", ()))})
                for record in self.store.list_records()]

    def update_status(self, task_id: str, status: TaskStatus, owner: str | None = None) -> Task:
        task = self.get(task_id)
        task.status = status
        if owner is not None:
            task.owner = owner
        self.save(task)
        return task

    def claim(self, task_id: str, owner: str, lease_seconds: float = 60) -> Task | None:
        with self.store.locked():
            task = self.get(task_id)
            now = time.time()
            active_lease = task.lease_until is not None and task.lease_until > now
            expired = task.lease_until is not None and task.lease_until <= now
            if task.status not in ("pending", "in_progress") or (active_lease and not expired):
                return None
            if expired:
                task.owner = None
                task.lease_until = None
            task.status = "in_progress"
            task.owner = owner
            task.lease_until = now + lease_seconds
            self._save_unlocked(task)
            return task

    def renew(self, task_id: str, owner: str, lease_seconds: float = 60) -> Task:
        with self.store.locked():
            task = self.get(task_id)
            if task.owner != owner or task.status != "in_progress":
                raise PermissionError("Only the active task owner can renew the lease.")
            task.lease_until = time.time() + lease_seconds
            self._save_unlocked(task)
            return task
