import time
from pathlib import Path

from code_agent_harness.background.manager import BackgroundJobManager
from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.background.job import JobStatus
from code_agent_harness.persistence.json_store import JsonStore


def test_background_job_completes_and_notifies(tmp_path: Path) -> None:
    manager = BackgroundJobManager(tmp_path, LocalEnvironment(tmp_path))
    job = manager.start("python -c \"print('ok')\"", timeout=10)

    for _ in range(50):
        current = manager.check(job.id)
        if current is not None and current.finished_at is not None:
            break
        time.sleep(0.05)

    notifications = manager.drain_notifications()
    assert notifications
    assert notifications[0].job_id == job.id


def test_restart_reconciles_running_job_as_lost(tmp_path: Path) -> None:
    JsonStore(tmp_path / ".harness" / "jobs").write(
        "job_orphan",
        {
            "id": "job_orphan",
            "command": "sleep 10",
            "status": "running",
            "started_at": 1.0,
            "finished_at": None,
            "result_path": None,
            "owner": "main",
            "heartbeat": None,
            "deadline": None,
        },
    )

    manager = BackgroundJobManager(tmp_path, LocalEnvironment(tmp_path))

    assert manager.check("job_orphan").status is JobStatus.LOST  # type: ignore[union-attr]


def test_cancel_stops_local_process_group(tmp_path: Path) -> None:
    manager = BackgroundJobManager(tmp_path, LocalEnvironment(tmp_path))
    job = manager.start("sleep 30", timeout=60)

    assert manager.cancel(job.id)
    for _ in range(40):
        current = manager.check(job.id)
        if current is not None and current.status is JobStatus.CANCELLED:
            break
        time.sleep(0.05)

    assert manager.check(job.id).status is JobStatus.CANCELLED  # type: ignore[union-attr]
