from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import TypeVar

from code_agent_harness.runtime.execution_scope import ExecutionScope

T = TypeVar("T")


class BoundedExecutionError(RuntimeError):
    pass


def run_bounded(operation: Callable[[], T], scope: ExecutionScope) -> T:
    """Run a blocking call while enforcing scope cancellation and deadline."""
    scope.check_active()
    result: list[T] = []
    errors: list[BaseException] = []

    def invoke() -> None:
        try:
            result.append(operation())
        except BaseException as exc:
            errors.append(exc)

    thread = threading.Thread(target=invoke, daemon=True)
    thread.start()
    while thread.is_alive():
        scope.check_active()
        wait = 0.05
        if scope.deadline is not None:
            wait = min(wait, max(0.0, scope.deadline - time.monotonic()))
        thread.join(wait)
    scope.check_active()
    if errors:
        raise errors[0]
    if not result:
        raise BoundedExecutionError("Bounded operation exited without a result.")
    return result[0]
