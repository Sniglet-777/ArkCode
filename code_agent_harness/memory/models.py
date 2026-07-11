from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import StrEnum


class MemoryStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    REJECTED = "rejected"


@dataclass
class MemoryRecord:
    id: str
    content: str
    source: str
    scope: str
    confidence: float
    status: MemoryStatus = MemoryStatus.PENDING
    version: int = 1
    created_at: float = field(default_factory=time.time)
    expires_at: float | None = None

    @classmethod
    def candidate(
        cls, content: str, source: str, scope: str, confidence: float = 0.5
    ) -> MemoryRecord:
        return cls(f"memory_{uuid.uuid4().hex[:10]}", content, source, scope, confidence)
