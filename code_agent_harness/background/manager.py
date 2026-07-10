from __future__ import annotations

import threading
import time
from dataclasses import asdict
from pathlib import Path

from code_agent_harness.background.job import BackgroundJob, BackgroundNotification, JobStatus
from code_agent_harness.environment.base import Environment
from code_agent_harness.persistence.artifact_store import ArtifactStore


class BackgroundJobManager:
    def __init__(self, root: Path, environment: Environment) -> None:
        self.root = root
        self.environment = environment
        self.artifacts = ArtifactStore(root)
        self.jobs: dict[str, BackgroundJob] = {}
        self._notifications: list[BackgroundNotification] = []

    def start(self, command: str, timeout: int = 120) -> BackgroundJob:
        job = BackgroundJob.create(command)
        self.jobs[job.id] = job
        thread = threading.Thread(target=self._run, args=(job, timeout), daemon=True)
        thread.start()
        return job

    def _run(self, job: BackgroundJob, timeout: int) -> None:
        result = self.environment.run_process(job.command, timeout=timeout)
        job.status = JobStatus.SUCCEEDED if result.exit_code == 0 else JobStatus.FAILED
        job.finished_at = time.time()
        path = self.artifacts.write_text("background", result.output)
        job.result_path = str(path)
        self._notifications.append(
            BackgroundNotification(job.id, job.status, f"{job.command} -> {job.status.value}")
        )

    def check(self, job_id: str) -> BackgroundJob | None:
        return self.jobs.get(job_id)

    def drain_notifications(self) -> list[BackgroundNotification]:
        notifications = list(self._notifications)
        self._notifications.clear()
        return notifications

    def snapshot(self) -> list[dict[str, object]]:
        return [asdict(job) for job in self.jobs.values()]

