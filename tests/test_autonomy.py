import threading
import time
from pathlib import Path

from code_agent_harness.agents.worker import AutonomousWorker, WorkerPolicy
from code_agent_harness.tasks.store import TaskStore


def test_idle_worker_does_not_call_runner(tmp_path: Path) -> None:
    calls: list[str] = []
    worker = AutonomousWorker(
        "w", TaskStore(tmp_path), lambda task, scope: calls.append(task.id) or "x"
    )
    worker.start()
    assert worker.step() == "idle"
    assert calls == []


def test_worker_claims_once_and_stops_at_budget(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    tasks.create("one")
    worker = AutonomousWorker("w", tasks, lambda task, scope: "done", WorkerPolicy(max_tasks=1))
    worker.start()

    assert worker.step() == "completed"
    assert worker.step() == "budget_exhausted"
    assert tasks.list()[0].owner is None


def test_write_task_requires_worktree(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    tasks.create("edit", "write source", effects=frozenset({"write"}))
    worker = AutonomousWorker("w", tasks, lambda task, scope: "must not run")
    worker.start()

    assert worker.step() == "worktree_required"


def test_pause_and_cancel_are_bounded(tmp_path: Path) -> None:
    worker = AutonomousWorker("w", TaskStore(tmp_path), lambda task, scope: "x")
    assert worker.step() == "paused"
    worker.cancel()
    assert worker.step() == "cancelled"


def test_timeout_stops_cooperative_runner_before_late_side_effect(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    tasks.create("slow")
    side_effect = tmp_path / "late.txt"

    def runner(task, scope):
        del task
        while not scope.cancellation.cancelled:
            time.sleep(0.005)
        return "stopped"

    worker = AutonomousWorker(
        "w", tasks, runner,
        WorkerPolicy(max_runtime_seconds=0.03, cancellation_grace_seconds=0.2),
    )
    worker.start()
    assert worker.step() == "timeout"
    time.sleep(0.05)
    assert not side_effect.exists()
    saved = tasks.list()[0]
    assert saved.status == "timed_out" and saved.owner is None and saved.lease_until is None


def test_runner_error_and_expired_claim_are_terminal_and_reclaimable(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    failed = tasks.create("failed")
    worker = AutonomousWorker("w", tasks, lambda task, scope: (_ for _ in ()).throw(ValueError("boom")))
    worker.start()
    assert worker.step() == "failed"
    assert tasks.get(failed.id).status == "failed"
    expired = tasks.create("expired")
    tasks.claim(expired.id, "dead", lease_seconds=-1)
    next_worker = AutonomousWorker("next", tasks, lambda task, scope: "reclaimed")
    next_worker.start()
    assert next_worker.step() == "completed"
    assert tasks.get(expired.id).result == "reclaimed"
