from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Literal

TaskStatus = Literal[
    "pending", "in_progress", "blocked", "completed", "failed", "cancelled", "timed_out"
]


@dataclass
class Task:
    id: str
    title: str
    description: str = ""
    status: TaskStatus = "pending"
    owner: str | None = None
    blocked_by: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    version: int = 0
    lease_until: float | None = None
    worktree_id: str | None = None
    result: str | None = None
    effects: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def create(
        cls, title: str, description: str = "", blocked_by: list[str] | None = None,
        effects: frozenset[str] | None = None,
    ) -> Task:
        effects = effects if effects is not None else (
            frozenset({"write"}) if description.strip().lower() == "write source" else frozenset()
        )
        return cls(
            id=f"task_{uuid.uuid4().hex[:8]}",
            title=title,
            description=description,
            blocked_by=blocked_by or [],
            effects=effects,
        )
