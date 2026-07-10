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
