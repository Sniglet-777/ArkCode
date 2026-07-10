from __future__ import annotations

import concurrent.futures
import uuid
from collections.abc import Callable
from dataclasses import dataclass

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

    def spawn(
        self,
        parent: ExecutionScope,
        spec: AgentSpec,
        runner: Callable[[ExecutionScope, str], AgentResult],
    ) -> str:
        if spec.depth > self.max_depth:
            raise ValueError("Subagent depth limit exceeded.")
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
            cancellation=parent.cancellation,
        )
        self._handles[handle] = self._executor.submit(runner, scope, spec.prompt)
        return handle

    def wait(self, handle: str, timeout: float | None = None) -> AgentResult:
        return self._handles[handle].result(timeout=timeout)

    def cancel(self, handle: str) -> bool:
        return self._handles[handle].cancel()

    def close(self) -> None:
        self._executor.shutdown(wait=True, cancel_futures=True)
