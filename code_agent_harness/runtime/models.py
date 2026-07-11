from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StopReason(StrEnum):
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    TURN_BUDGET = "turn_budget"
    TOOL_BUDGET = "tool_budget"
    DEADLINE = "deadline"
    ERROR = "error"


@dataclass(frozen=True)
class AgentTurnResult:
    text: str
    turns: int
    stopped: bool
    reason: StopReason = StopReason.COMPLETED
