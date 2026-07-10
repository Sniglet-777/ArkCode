from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from code_agent_harness.tasks.models import Task
from code_agent_harness.tasks.store import TaskStore


@dataclass(frozen=True)
class WorkerPolicy:
    max_tasks: int = 10
    max_runtime_seconds: float = 300
    require_worktree_for_write: bool = True


class AutonomousWorker:
    def __init__(
        self,
        worker_id: str,
        tasks: TaskStore,
        runner: Callable[[Task], str],
        policy: WorkerPolicy | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.worker_id = worker_id
        self.tasks = tasks
        self.runner = runner
        self.policy = policy or WorkerPolicy()
        self.clock = clock
        self.started_at = clock()
        self.completed = 0
        self.paused = True
        self.cancelled = False
        self.last_heartbeat = self.started_at

    def start(self) -> None:
        self.paused = False

    def pause(self) -> None:
        self.paused = True

    def cancel(self) -> None:
        self.cancelled = True

    def step(self) -> str:
        now = self.clock()
        self.last_heartbeat = now
        if self.cancelled:
            return "cancelled"
        if self.paused:
            return "paused"
        if self.completed >= self.policy.max_tasks:
            return "budget_exhausted"
        if now - self.started_at >= self.policy.max_runtime_seconds:
            return "budget_exhausted"
        for task in self.tasks.list():
            if task.status != "pending":
                continue
            claimed = self.tasks.claim(task.id, self.worker_id)
            if claimed is None:
                continue
            if (
                self.policy.require_worktree_for_write
                and "write" in claimed.description.lower()
                and claimed.worktree_id is None
            ):
                self.tasks.update_status(claimed.id, "blocked", owner=self.worker_id)
                return "worktree_required"
            result = self.runner(claimed)
            claimed.result = result
            claimed.status = "completed"
            self.tasks.save(claimed)
            self.completed += 1
            return "completed"
        return "idle"
