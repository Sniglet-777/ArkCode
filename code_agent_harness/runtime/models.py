from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentTurnResult:
    text: str
    turns: int
    stopped: bool
