from __future__ import annotations

from code_agent_harness.tasks.store import TaskStore


class TaskGraph:
    def __init__(self, store: TaskStore) -> None:
        self.store = store

    def can_start(self, task_id: str) -> bool:
        task = self.store.get(task_id)
        for dep_id in task.blocked_by:
            try:
                dependency = self.store.get(dep_id)
            except FileNotFoundError:
                return False
            if dependency.status != "completed":
                return False
        return True

