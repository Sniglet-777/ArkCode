from __future__ import annotations

import threading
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
                and "write" in claimed.effects
                and claimed.worktree_id is None
            ):
                claimed.status = "blocked"
                claimed.owner = None
                claimed.lease_until = None
                claimed.result = "worktree required"
                self.tasks.save(claimed)
                return "worktree_required"
            result_box: list[str] = []
            error_box: list[BaseException] = []
            runner_thread = threading.Thread(
                target=self._run_runner, args=(claimed, result_box, error_box), daemon=True
            )
            runner_thread.start()
            remaining = max(0.0, self.policy.max_runtime_seconds - (self.clock() - self.started_at))
            runner_thread.join(remaining)
            if runner_thread.is_alive() or self.cancelled:
                claimed.status = "blocked"
                claimed.result = "cancelled" if self.cancelled else "runtime deadline exceeded"
                claimed.owner = None
                claimed.lease_until = None
                self.tasks.save(claimed)
                return "cancelled" if self.cancelled else "timeout"
            if error_box:
                claimed.status = "blocked"
                claimed.result = str(error_box[0])
                claimed.owner = None
                claimed.lease_until = None
                self.tasks.save(claimed)
                return "failed"
            result = result_box[0]
            claimed.result = result
            claimed.status = "completed"
            claimed.lease_until = None
            self.tasks.save(claimed)
            self.completed += 1
            return "completed"
        return "idle"

    def _run_runner(
        self, task: Task, result_box: list[str], error_box: list[BaseException]
    ) -> None:
        try:
            result_box.append(self.runner(task))
        except BaseException as exc:
            error_box.append(exc)
