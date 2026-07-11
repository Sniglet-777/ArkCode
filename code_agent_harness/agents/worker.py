from __future__ import annotations

import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from code_agent_harness.runtime.execution_scope import ExecutionScope
from code_agent_harness.tasks.models import Task
from code_agent_harness.tasks.store import TaskStore, VersionConflict


class RunnerMode(StrEnum):
    COOPERATIVE = "cooperative"
    PROCESS = "process"
    SUBPROCESS = "subprocess"
    CONTAINER = "container"


class HardRunnerHandle(Protocol):
    def is_alive(self) -> bool: ...
    def wait(self, timeout: float) -> bool: ...
    def terminate(self) -> None: ...
    def kill(self) -> None: ...
    def result(self) -> str: ...
    def close(self) -> None: ...


class HardRunner(Protocol):
    def start(self, task: Task, scope: ExecutionScope) -> HardRunnerHandle: ...


@dataclass(frozen=True)
class WorkerPolicy:
    max_tasks: int = 10
    max_runtime_seconds: float = 300
    require_worktree_for_write: bool = True
    cancellation_grace_seconds: float = 1
    kill_grace_seconds: float = 1


@dataclass(frozen=True)
class CloseReport:
    stopped: bool
    active_task_id: str | None = None
    runner_mode: RunnerMode | None = None


_HARD_EFFECTS = frozenset(
    {"write", "shell", "network", "process", "external", "external_side_effect"}
)


class AutonomousWorker:
    def __init__(
        self,
        worker_id: str,
        tasks: TaskStore,
        runner: Callable[[Task, ExecutionScope], str] | HardRunner,
        policy: WorkerPolicy | None = None,
        clock: Callable[[], float] = time.monotonic,
        runner_mode: RunnerMode = RunnerMode.COOPERATIVE,
    ) -> None:
        self.worker_id = worker_id
        self.tasks = tasks
        self.runner = runner
        self.runner_mode = runner_mode
        self.policy = policy or WorkerPolicy()
        self.clock = clock
        self.started_at = clock()
        self.completed = 0
        self.paused = True
        self.cancelled = False
        self.last_heartbeat = self.started_at
        self._active_scope: ExecutionScope | None = None
        self._active_task_id: str | None = None
        self._runner_thread: threading.Thread | None = None
        self._hard_handle: HardRunnerHandle | None = None
        self._state_lock = threading.Lock()

    def start(self) -> None:
        self.paused = False

    def pause(self) -> None:
        self.paused = True

    def cancel(self) -> None:
        self.cancelled = True
        with self._state_lock:
            if self._active_scope is not None:
                self._active_scope.cancellation.cancel()

    def health(self) -> dict[str, object]:
        with self._state_lock:
            thread_alive = self._runner_thread is not None and self._runner_thread.is_alive()
            handle_alive = self._hard_handle is not None and self._hard_handle.is_alive()
            return {
                "worker_id": self.worker_id,
                "active_task_id": self._active_task_id,
                "runner_mode": self.runner_mode.value,
                "runner_alive": thread_alive or handle_alive,
                "cancelled": self.cancelled,
            }

    def close(self, timeout: float = 2) -> CloseReport:
        self.cancel()
        deadline = time.monotonic() + max(0.0, timeout)
        with self._state_lock:
            thread = self._runner_thread
            handle = self._hard_handle
            task_id = self._active_task_id
        if handle is not None and handle.is_alive():
            self._stop_hard_handle(handle, max(0.0, deadline - time.monotonic()))
        if thread is not None:
            thread.join(max(0.0, deadline - time.monotonic()))
        alive = bool(thread and thread.is_alive()) or bool(handle and handle.is_alive())
        return CloseReport(
            not alive, task_id if alive else None, self.runner_mode if alive else None
        )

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
            if task.status == "pending":
                pass
            elif task.status == "in_progress" and not task.execution_active:
                if task.lease_until is None or task.lease_until > time.time():
                    continue
            else:
                continue
            claimed = self.tasks.claim(
                task.id, self.worker_id, lease_seconds=self.policy.max_runtime_seconds + 5
            )
            if claimed is None:
                continue
            if (
                self.policy.require_worktree_for_write
                and "write" in claimed.effects
                and claimed.worktree_id is None
            ):
                self.tasks.transition(
                    claimed.id, owner=self.worker_id, execution_id=claimed.execution_id or "",
                    from_statuses=frozenset({"in_progress"}),
                    status="blocked", result="worktree required", release=True,
                    execution_active=False,
                )
                return "worktree_required"
            if self.runner_mode is RunnerMode.COOPERATIVE and claimed.effects & _HARD_EFFECTS:
                self.tasks.transition(
                    claimed.id, owner=self.worker_id, execution_id=claimed.execution_id or "",
                    from_statuses=frozenset({"in_progress"}),
                    status="blocked",
                    result="hard-cancellable runner required for side-effecting deadline task",
                    release=True, execution_active=False,
                )
                return "runner_mode_required"
            scope = self._make_scope(claimed)
            with self._state_lock:
                self._active_scope = scope
                self._active_task_id = claimed.id
            if self.runner_mode is RunnerMode.COOPERATIVE:
                return self._run_cooperative(claimed, scope)
            return self._run_hard(claimed, scope)
        return "idle"

    def _make_scope(self, task: Task) -> ExecutionScope:
        return ExecutionScope(
            session_id=f"worker:{self.worker_id}", agent_id=self.worker_id,
            workspace=self.tasks.root, capabilities=frozenset({"read", *task.effects}),
            max_turns=1, max_tool_calls=1,
            deadline=time.monotonic() + max(
                0.0, self.policy.max_runtime_seconds - (self.clock() - self.started_at)
            ),
        )

    def _run_cooperative(self, task: Task, scope: ExecutionScope) -> str:
        result_box: list[str] = []
        error_box: list[BaseException] = []
        thread = threading.Thread(
            target=self._cooperative_target,
            args=(task.id, task.execution_id or "", scope, result_box, error_box),
            daemon=False,
            name=f"autonomous-{self.worker_id}-{task.id}",
        )
        with self._state_lock:
            self._runner_thread = thread
        thread.start()
        remaining = max(0.0, self.policy.max_runtime_seconds - (self.clock() - self.started_at))
        thread.join(remaining)
        if thread.is_alive() or self.cancelled:
            reason = "cancelled" if self.cancelled else "runtime deadline exceeded"
            self._request_cancelling(task.id, task.execution_id or "", reason)
            scope.cancellation.cancel()
            thread.join(self.policy.cancellation_grace_seconds)
            if thread.is_alive():
                self._mark_stuck(
                    task.id, task.execution_id or "",
                    "cancellation requested; cooperative runner did not stop",
                )
                return "stuck"
            self._finalize_cancelled(task.id, task.execution_id or "", reason)
            return "cancelled" if self.cancelled else "timeout"
        return self._finish(task.id, task.execution_id or "", result_box, error_box)

    def _cooperative_target(
        self, task_id: str, execution_id: str, scope: ExecutionScope,
        result_box: list[str], error_box: list[BaseException],
    ) -> None:
        try:
            task = self.tasks.get(task_id)
            assert callable(self.runner)
            result_box.append(self.runner(task, scope))
        except BaseException as exc:
            error_box.append(exc)
        finally:
            # A runner may exit after step()/close() reported it as stuck. Only
            # this observed exit permits owner/lease release.
            current = self.tasks.get(task_id)
            if current.status in ("cancelling", "stuck"):
                self._finalize_cancelled(
                    task_id, execution_id, current.result or "cancelled"
                )
            with self._state_lock:
                self._runner_thread = None
                self._active_scope = None
                self._active_task_id = None

    def _run_hard(self, task: Task, scope: ExecutionScope) -> str:
        runner = self.runner
        if not hasattr(runner, "start"):
            self._fail(task.id, task.execution_id or "", "hard runner does not implement start()")
            return "failed"
        try:
            handle = runner.start(task, scope)
        except BaseException as exc:
            self._fail(task.id, task.execution_id or "", str(exc))
            with self._state_lock:
                self._active_scope = None
                self._active_task_id = None
            return "failed"
        with self._state_lock:
            self._hard_handle = handle
        deadline = scope.deadline or time.monotonic()
        while handle.is_alive() and not self.cancelled and time.monotonic() < deadline:
            handle.wait(min(0.05, max(0.0, deadline - time.monotonic())))
        if handle.is_alive() or self.cancelled:
            reason = "cancelled" if self.cancelled else "runtime deadline exceeded"
            self._request_cancelling(task.id, task.execution_id or "", reason)
            scope.cancellation.cancel()
            stopped = self._stop_hard_handle(
                handle, self.policy.cancellation_grace_seconds + self.policy.kill_grace_seconds
            )
            if not stopped:
                self._mark_stuck(
                    task.id, task.execution_id or "",
                    "hard runner termination failed; cleanup required",
                )
                return "stuck"
            self._finalize_cancelled(task.id, task.execution_id or "", reason)
            return "cancelled" if self.cancelled else "timeout"
        try:
            result = handle.result()
        except BaseException as exc:
            self._fail(task.id, task.execution_id or "", str(exc))
            return "failed"
        finally:
            handle.close()
            with self._state_lock:
                self._hard_handle = None
                self._active_scope = None
                self._active_task_id = None
        self._complete(task.id, task.execution_id or "", result)
        return "completed"

    def _stop_hard_handle(self, handle: HardRunnerHandle, timeout: float) -> bool:
        started = time.monotonic()
        try:
            handle.terminate()
        except BaseException:
            return False
        graceful = min(self.policy.cancellation_grace_seconds, max(0.0, timeout))
        try:
            stopped = handle.wait(graceful)
        except BaseException:
            return False
        if not stopped:
            try:
                handle.kill()
            except BaseException:
                return False
            remaining = max(0.0, timeout - (time.monotonic() - started))
            try:
                stopped = handle.wait(min(self.policy.kill_grace_seconds, remaining))
            except BaseException:
                return False
        if stopped:
            handle.close()
            with self._state_lock:
                if self._hard_handle is handle:
                    self._hard_handle = None
                    self._active_scope = None
                    self._active_task_id = None
        return stopped

    def _finish(
        self, task_id: str, execution_id: str,
        results: list[str], errors: list[BaseException],
    ) -> str:
        if errors:
            self._fail(task_id, execution_id, str(errors[0]))
            return "failed"
        self._complete(task_id, execution_id, results[0])
        return "completed"

    def _request_cancelling(self, task_id: str, execution_id: str, result: str) -> None:
        with suppress(VersionConflict):
            self.tasks.transition(
                task_id, owner=self.worker_id, execution_id=execution_id,
                from_statuses=frozenset({"in_progress"}),
                status="cancelling", result=result, execution_active=True,
            )

    def _mark_stuck(self, task_id: str, execution_id: str, result: str) -> None:
        with suppress(VersionConflict):
            self.tasks.transition(
                task_id, owner=self.worker_id, execution_id=execution_id,
                from_statuses=frozenset({"cancelling"}),
                status="stuck", result=result, execution_active=True,
            )

    def _finalize_cancelled(self, task_id: str, execution_id: str, result: str) -> None:
        with suppress(VersionConflict):
            self.tasks.transition(
                task_id, owner=self.worker_id, execution_id=execution_id,
                from_statuses=frozenset({"cancelling", "stuck"}), status="cancelled",
                result=result, release=True, execution_active=False,
            )

    def _fail(self, task_id: str, execution_id: str, result: str) -> None:
        self.tasks.transition(
            task_id, owner=self.worker_id, execution_id=execution_id,
            from_statuses=frozenset({"in_progress"}),
            status="failed", result=result, release=True, execution_active=False,
        )

    def _complete(self, task_id: str, execution_id: str, result: str) -> None:
        self.tasks.transition(
            task_id, owner=self.worker_id, execution_id=execution_id,
            from_statuses=frozenset({"in_progress"}),
            status="completed", result=result, release=True, execution_active=False,
        )
        self.completed += 1
