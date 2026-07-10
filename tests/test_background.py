import time
from pathlib import Path

from code_agent_harness.background.manager import BackgroundJobManager
from code_agent_harness.environment.local import LocalEnvironment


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
