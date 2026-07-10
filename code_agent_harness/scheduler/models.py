from __future__ import annotations

import uuid
from dataclasses import dataclass, field


@dataclass
class Schedule:
    id: str
    cron: str
    prompt: str
    owner: str
    enabled: bool = True
    run_budget: int = 10
    last_fire_key: str | None = None

    @classmethod
    def create(cls, cron: str, prompt: str, owner: str) -> Schedule:
        return cls(f"schedule_{uuid.uuid4().hex[:10]}", cron, prompt, owner)


@dataclass
class Trigger:
    id: str
    schedule_id: str
    due_at: str
    state: str = "pending"
    result: str | None = None
    created_at: float = field(default_factory=__import__("time").time)
