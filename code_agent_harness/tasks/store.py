from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path

from code_agent_harness.persistence.json_store import JsonStore
from code_agent_harness.tasks.models import Task, TaskStatus


class TaskStore:
    def __init__(self, root: Path) -> None:
        self.store = JsonStore(root / ".harness" / "tasks")

    def create(
        self,
        title: str,
        description: str = "",
        blocked_by: list[str] | None = None,
    ) -> Task:
        task = Task.create(title, description, blocked_by)
        self.save(task)
        return task

    def save(self, task: Task) -> None:
        task.updated_at = time.time()
        task.version += 1
        self.store.write(task.id, asdict(task))

    def get(self, task_id: str) -> Task:
        return Task(**self.store.read(task_id))

    def list(self) -> list[Task]:
        return [Task(**record) for record in self.store.list_records()]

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
            if task.status != "pending" or task.owner is not None or active_lease:
                return None
            task.status = "in_progress"
            task.owner = owner
            task.lease_until = now + lease_seconds
            self.save(task)
            return task

    def renew(self, task_id: str, owner: str, lease_seconds: float = 60) -> Task:
        with self.store.locked():
            task = self.get(task_id)
            if task.owner != owner or task.status != "in_progress":
                raise PermissionError("Only the active task owner can renew the lease.")
            task.lease_until = time.time() + lease_seconds
            self.save(task)
            return task
