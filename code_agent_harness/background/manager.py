from __future__ import annotations

import threading
import time
from dataclasses import asdict
from pathlib import Path

from code_agent_harness.background.job import BackgroundJob, BackgroundNotification, JobStatus
from code_agent_harness.environment.base import Environment, ProcessResult
from code_agent_harness.persistence.artifact_store import ArtifactStore
from code_agent_harness.persistence.json_store import JsonStore


class BackgroundJobManager:
    def __init__(self, root: Path, environment: Environment) -> None:
        self.root = root
        self.environment = environment
        self.artifacts = ArtifactStore(root)
        self.jobs: dict[str, BackgroundJob] = {}
        self._notifications: list[BackgroundNotification] = []
        self.store = JsonStore(root / ".harness" / "jobs")
        self._lock = threading.RLock()
        self._cancellations: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._load_and_reconcile()

    def _load_and_reconcile(self) -> None:
        for record in self.store.list_records():
            record["status"] = JobStatus(record["status"])
            job = BackgroundJob(**record)
            if job.status == JobStatus.RUNNING:
                job.status = JobStatus.LOST
                job.finished_at = time.time()
                self._persist(job)
            self.jobs[job.id] = job

    def _persist(self, job: BackgroundJob) -> None:
        data = asdict(job)
        data["status"] = job.status.value
        self.store.write(job.id, data)

    def start(self, command: str, timeout: int = 120) -> BackgroundJob:
        job = BackgroundJob.create(command)
        job.deadline = time.time() + timeout
        with self._lock:
            self.jobs[job.id] = job
            self._cancellations[job.id] = threading.Event()
            self._persist(job)
        thread = threading.Thread(target=self._run, args=(job, timeout), daemon=False)
        self._threads[job.id] = thread
        thread.start()
        return job

    def _run(self, job: BackgroundJob, timeout: int) -> None:
        try:
            result = self.environment.run_process_cancellable(
                job.command, timeout, self._cancellations[job.id]
            )
        except Exception as exc:
            result = ProcessResult(1, "", f"Process launch failed: {exc}")
        with self._lock:
            if job.status == JobStatus.CANCELLED:
                return
            job.status = JobStatus.SUCCEEDED if result.exit_code == 0 else JobStatus.FAILED
            job.finished_at = time.time()
            job.heartbeat = job.finished_at
            path = self.artifacts.write_text("background", result.output)
            job.result_path = str(path)
            self._persist(job)
            self._notifications.append(
                BackgroundNotification(job.id, job.status, f"{job.command} -> {job.status.value}")
            )

    def check(self, job_id: str) -> BackgroundJob | None:
        return self.jobs.get(job_id)

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self.jobs.get(job_id)
            if job is None or job.status != JobStatus.RUNNING:
                return False
            job.status = JobStatus.CANCELLED
            job.finished_at = time.time()
            cancellation = self._cancellations.get(job_id)
            if cancellation is not None:
                cancellation.set()
            self._persist(job)
            return True

    def drain_notifications(self) -> list[BackgroundNotification]:
        notifications = list(self._notifications)
        self._notifications.clear()
        return notifications

    def snapshot(self) -> list[dict[str, object]]:
        return [asdict(job) for job in self.jobs.values()]

    def close(self, timeout: float = 2) -> None:
        for job_id, job in list(self.jobs.items()):
            if job.status == JobStatus.RUNNING:
                self.cancel(job_id)
        for thread in list(self._threads.values()):
            thread.join(timeout=timeout)
