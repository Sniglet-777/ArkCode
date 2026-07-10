from pathlib import Path

from code_agent_harness.agents.worker import AutonomousWorker, WorkerPolicy
from code_agent_harness.tasks.store import TaskStore


def test_idle_worker_does_not_call_runner(tmp_path: Path) -> None:
    calls: list[str] = []
    worker = AutonomousWorker("w", TaskStore(tmp_path), lambda task: calls.append(task.id) or "x")
    worker.start()
    assert worker.step() == "idle"
    assert calls == []


def test_worker_claims_once_and_stops_at_budget(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    tasks.create("one")
    worker = AutonomousWorker("w", tasks, lambda task: "done", WorkerPolicy(max_tasks=1))
    worker.start()

    assert worker.step() == "completed"
    assert worker.step() == "budget_exhausted"
    assert tasks.list()[0].owner == "w"


def test_write_task_requires_worktree(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    tasks.create("edit", "write source")
    worker = AutonomousWorker("w", tasks, lambda task: "must not run")
    worker.start()

    assert worker.step() == "worktree_required"


def test_pause_and_cancel_are_bounded(tmp_path: Path) -> None:
    worker = AutonomousWorker("w", TaskStore(tmp_path), lambda task: "x")
    assert worker.step() == "paused"
    worker.cancel()
    assert worker.step() == "cancelled"
