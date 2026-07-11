from __future__ import annotations

import concurrent.futures
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from code_agent_harness.runtime.cancellation import CancellationToken
from code_agent_harness.runtime.execution_scope import ExecutionScope


@dataclass(frozen=True)
class AgentSpec:
    prompt: str
    capabilities: frozenset[str]
    max_turns: int = 10
    depth: int = 1


@dataclass(frozen=True)
class AgentResult:
    status: str
    summary: str
    artifacts: tuple[str, ...] = ()
    change_set_id: str | None = None


class AgentSupervisor:
    def __init__(self, max_children: int = 4, max_depth: int = 1) -> None:
        self.max_children = max_children
        self.max_depth = max_depth
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_children)
        self._handles: dict[str, concurrent.futures.Future[AgentResult]] = {}
        self._completed: dict[str, concurrent.futures.Future[AgentResult]] = {}
        self._scopes: dict[str, ExecutionScope] = {}
        self._lock = threading.RLock()

    def spawn(
        self,
        parent: ExecutionScope,
        spec: AgentSpec,
        runner: Callable[[ExecutionScope, str], AgentResult],
    ) -> str:
        if spec.depth != 1:
            raise ValueError("Subagent depth is derived from the parent scope.")
        child_depth = parent.depth + 1
        if child_depth > self.max_depth:
            raise ValueError("Subagent depth limit exceeded.")
        with self._lock:
            if len(self._handles) >= self.max_children:
                raise RuntimeError("Subagent child limit exceeded.")
        if not spec.capabilities.issubset(parent.capabilities):
            raise PermissionError("Subagent capabilities must be a subset of the parent scope.")
        handle = f"agent_{uuid.uuid4().hex[:10]}"
        scope = ExecutionScope(
            session_id=parent.session_id,
            agent_id=handle,
            parent_agent_id=parent.agent_id,
            workspace=parent.workspace,
            capabilities=spec.capabilities,
            max_turns=min(spec.max_turns, parent.max_turns),
            max_tool_calls=parent.max_tool_calls,
            deadline=parent.deadline,
            cancellation=CancellationToken(parent.cancellation),
            depth=child_depth,
        )
        future = self._executor.submit(runner, scope, spec.prompt)
        with self._lock:
            self._scopes[handle] = scope
            self._handles[handle] = future
        future.add_done_callback(lambda completed: self._on_done(handle, completed))
        return handle

    def wait(self, handle: str, timeout: float | None = None) -> AgentResult:
        with self._lock:
            future = self._handles.get(handle) or self._completed[handle]
        return future.result(timeout=timeout)

    def cancel(self, handle: str) -> bool:
        with self._lock:
            scope = self._scopes.get(handle)
            future = self._handles.get(handle)
        if scope is None or future is None:
            return False
        scope.cancellation.cancel()
        future.cancel()
        return True

    def close(self, timeout: float = 2) -> bool:
        with self._lock:
            scopes = list(self._scopes.values())
        for scope in scopes:
            scope.cancellation.cancel()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self._lock:
                if not self._handles:
                    self._executor.shutdown(wait=False, cancel_futures=True)
                    return True
            time.sleep(0.01)
        self._executor.shutdown(wait=False, cancel_futures=True)
        return False

    def _on_done(
        self, handle: str, future: concurrent.futures.Future[AgentResult]
    ) -> None:
        with self._lock:
            self._handles.pop(handle, None)
            self._scopes.pop(handle, None)
            self._completed[handle] = future
