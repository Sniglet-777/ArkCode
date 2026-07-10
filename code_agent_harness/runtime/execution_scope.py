from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from code_agent_harness.runtime.cancellation import CancellationToken


@dataclass(frozen=True)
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

    def check_active(self) -> None:
        self.cancellation.raise_if_cancelled()
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise RuntimeError("Execution deadline exceeded.")
