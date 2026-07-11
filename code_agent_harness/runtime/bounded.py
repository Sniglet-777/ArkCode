from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar, cast

from code_agent_harness.runtime.execution_scope import ExecutionScope

T = TypeVar("T")
U = TypeVar("U")
ExecutionState = Literal["running", "cancelling", "completed", "failed", "stuck"]


class BoundedExecutionError(RuntimeError):
    pass


class ActiveExecutionLimitError(BoundedExecutionError):
    pass


class HardExecutionUnavailable(BoundedExecutionError):
    pass


@dataclass(frozen=True)
class ExecutionSnapshot:
    execution_id: str
    kind: str
    session_id: str
    agent_id: str
    effect: str
    started_at: float
    state: ExecutionState
    alive: bool
    discarded: bool


@dataclass(frozen=True)
class ExecutionCloseReport:
    clean: bool
    active_execution_ids: tuple[str, ...]


class _Execution(Generic[T]):
    def __init__(
        self,
        execution_id: str,
        kind: str,
        effect: str,
        scope: ExecutionScope,
        started_at: float,
    ) -> None:
        self.execution_id = execution_id
        self.kind = kind
        self.effect = effect
        self.scope = scope
        self.started_at = started_at
        self.state: ExecutionState = "running"
        self.thread: threading.Thread | None = None
        self.completed = threading.Event()
        self.result: T | None = None
        self.error: BaseException | None = None
        self.discarded = False


class BoundedExecutionManager:
    """Track cooperative in-process calls without pretending to kill threads."""

    _HARD_EFFECTS = frozenset(
        {"write", "shell", "network", "process", "external", "external_side_effect"}
    )

    def __init__(self, max_active: int = 8) -> None:
        if max_active < 1:
            raise ValueError("max_active must be positive")
        self.max_active = max_active
        self._active: dict[str, _Execution[Any]] = {}
        self._history: dict[str, ExecutionSnapshot] = {}
        self._lock = threading.RLock()

    def run(
        self,
        operation: Callable[[], T],
        scope: ExecutionScope,
        *,
        kind: str,
        effect: str = "read",
        require_hard: bool = False,
    ) -> T:
        scope.check_active()
        if require_hard and effect in self._HARD_EFFECTS:
            raise HardExecutionUnavailable(
                f"Hard execution adapter unavailable for {kind} effect {effect}."
            )
        execution = _Execution[T](
            uuid.uuid4().hex,
            kind,
            effect,
            scope,
            time.monotonic(),
        )
        with self._lock:
            if len(self._active) >= self.max_active:
                raise ActiveExecutionLimitError(
                    f"Cooperative execution limit reached ({self.max_active})."
                )
            self._active[execution.execution_id] = execution

        thread = threading.Thread(
            target=self._invoke,
            args=(execution, operation),
            daemon=False,
            name=f"bounded-{kind}-{execution.execution_id[:8]}",
        )
        execution.thread = thread
        thread.start()
        try:
            while thread.is_alive():
                try:
                    scope.check_active()
                except RuntimeError:
                    self._request_cancel(execution)
                    raise
                wait = 0.05
                if scope.deadline is not None:
                    wait = min(wait, max(0.0, scope.deadline - time.monotonic()))
                thread.join(wait)
            scope.check_active()
        except RuntimeError:
            if thread.is_alive():
                self._request_cancel(execution)
            raise
        if execution.error is not None:
            raise execution.error
        return cast(T, execution.result)

    def _invoke(self, execution: _Execution[T], operation: Callable[[], T]) -> None:
        try:
            result = operation()
        except BaseException as exc:
            execution.error = exc
            final_state: ExecutionState = "failed"
        else:
            execution.result = result
            final_state = "completed"
        finally:
            with self._lock:
                if execution.state in ("cancelling", "stuck"):
                    execution.discarded = True
                execution.state = final_state
                execution.completed.set()
                self._active.pop(execution.execution_id, None)
                execution.thread = None
                self._history[execution.execution_id] = self._snapshot(execution)

    def _request_cancel(self, execution: _Execution[U]) -> None:
        execution.scope.cancellation.cancel()
        with self._lock:
            if execution.state == "running":
                execution.state = "cancelling"

    def active(self) -> tuple[ExecutionSnapshot, ...]:
        with self._lock:
            return tuple(self._snapshot(item) for item in self._active.values())

    def history(self) -> tuple[ExecutionSnapshot, ...]:
        with self._lock:
            return tuple(self._history.values())

    def health(self) -> dict[str, object]:
        active = self.active()
        return {
            "active": len(active),
            "cancelling": sum(item.state == "cancelling" for item in active),
            "stuck": sum(item.state == "stuck" for item in active),
            "max_active": self.max_active,
            "cooperative_execution": "implemented",
            "process_hard_runner": "adapter_unavailable",
            "subprocess_hard_runner": "adapter_unavailable",
            "container_hard_runner": "adapter_unavailable",
        }

    def close(self, timeout: float = 2) -> ExecutionCloseReport:
        deadline = time.monotonic() + max(0.0, timeout)
        with self._lock:
            executions = list(self._active.values())
        for execution in executions:
            self._request_cancel(execution)
        for execution in executions:
            thread = execution.thread
            if thread is not None:
                thread.join(max(0.0, deadline - time.monotonic()))
        with self._lock:
            for execution in self._active.values():
                if execution.state == "cancelling":
                    execution.state = "stuck"
            active_ids = tuple(sorted(self._active))
        return ExecutionCloseReport(not active_ids, active_ids)

    @staticmethod
    def _snapshot(execution: _Execution[U]) -> ExecutionSnapshot:
        thread = execution.thread
        return ExecutionSnapshot(
            execution.execution_id,
            execution.kind,
            execution.scope.session_id,
            execution.scope.agent_id,
            execution.effect,
            execution.started_at,
            execution.state,
            bool(thread and thread.is_alive()),
            execution.discarded,
        )


_DEFAULT_MANAGER = BoundedExecutionManager()


def run_bounded(
    operation: Callable[[], T],
    scope: ExecutionScope,
    *,
    manager: BoundedExecutionManager | None = None,
    kind: str = "operation",
    effect: str = "read",
    require_hard: bool = False,
) -> T:
    """Compatibility facade over the tracked cooperative execution manager."""
    return (manager or _DEFAULT_MANAGER).run(
        operation, scope, kind=kind, effect=effect, require_hard=require_hard
    )
