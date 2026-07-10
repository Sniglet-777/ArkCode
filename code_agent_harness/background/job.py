from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class JobStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class BackgroundJob:
    id: str
    command: str
    status: JobStatus = JobStatus.RUNNING
    started_at: float = field(default_factory=__import__("time").time)
    finished_at: float | None = None
    result_path: str | None = None

    @classmethod
    def create(cls, command: str) -> BackgroundJob:
        import uuid

        return cls(id=f"job_{uuid.uuid4().hex[:8]}", command=command)


@dataclass(frozen=True)
class BackgroundNotification:
    job_id: str
    status: JobStatus
    message: str
