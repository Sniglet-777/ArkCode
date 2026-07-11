from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from code_agent_harness.runtime.cancellation import CancellationToken


class ScopeInactiveError(RuntimeError):
    pass


@dataclass
class ExecutionScope:
    session_id: str
    agent_id: str
    workspace: Path
    capabilities: frozenset[str]
    max_turns: int
    max_tool_calls: int
    deadline: float | None = None
    parent_agent_id: str | None = None
    cancellation: CancellationToken = field(default_factory=CancellationToken)
    depth: int = 0
    turns_used: int = 0
    tool_calls_used: int = 0
    _budget_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def check_active(self) -> None:
        self.cancellation.raise_if_cancelled()
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise ScopeInactiveError("Execution deadline exceeded.")

    def consume_turn(self, limit: int | None = None) -> None:
        self.check_active()
        effective_limit = self.max_turns if limit is None else min(self.max_turns, limit)
        with self._budget_lock:
            if self.turns_used >= effective_limit:
                raise RuntimeError("Turn budget exhausted.")
            self.turns_used += 1

    def consume_tool_call(self) -> None:
        self.check_active()
        with self._budget_lock:
            if self.tool_calls_used >= self.max_tool_calls:
                raise RuntimeError("Tool-call budget exhausted.")
            self.tool_calls_used += 1
