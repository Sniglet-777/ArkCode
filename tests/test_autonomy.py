import threading
import time
from pathlib import Path

from code_agent_harness.agents.worker import AutonomousWorker, RunnerMode, WorkerPolicy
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
    assert saved.status == "cancelled" and saved.owner is None and saved.lease_until is None


def test_runner_error_and_expired_claim_are_terminal_and_reclaimable(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    failed = tasks.create("failed")
    worker = AutonomousWorker(
        "w", tasks, lambda task, scope: (_ for _ in ()).throw(ValueError("boom"))
    )
    worker.start()
    assert worker.step() == "failed"
    assert tasks.get(failed.id).status == "failed"
    expired = tasks.create("expired")
    claimed = tasks.claim(expired.id, "dead", lease_seconds=-1)
    assert claimed is not None
    claimed.execution_active = False
    tasks.save(claimed)
    next_worker = AutonomousWorker("next", tasks, lambda task, scope: "reclaimed")
    next_worker.start()
    assert next_worker.step() == "completed"
    assert tasks.get(expired.id).result == "reclaimed"


def test_uncooperative_runner_stays_owned_and_close_reports_live_runner(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    task = tasks.create("uncooperative")
    release = threading.Event()
    entered = threading.Event()

    def runner(task, scope):
        del task, scope
        entered.set()
        release.wait(2)
        return "eventually stopped"

    worker = AutonomousWorker(
        "owner", tasks, runner,
        WorkerPolicy(max_runtime_seconds=0.02, cancellation_grace_seconds=0.01),
    )
    worker.start()
    try:
        assert worker.step() == "stuck"
        assert entered.is_set()
        saved = tasks.get(task.id)
        assert saved.status == "stuck"
        assert saved.owner == "owner" and saved.lease_until is not None
        assert saved.execution_active

        other = AutonomousWorker("other", tasks, lambda task, scope: "duplicate")
        other.start()
        assert other.step() == "idle"
        report = worker.close(timeout=0.01)
        assert not report.stopped and report.active_task_id == task.id
        assert worker.health()["runner_alive"] is True
    finally:
        release.set()
        deadline = time.monotonic() + 1
        while worker.health()["runner_alive"] and time.monotonic() < deadline:
            time.sleep(0.005)
    saved = tasks.get(task.id)
    assert saved.status == "cancelled" and saved.owner is None and saved.lease_until is None


def test_cooperative_cancel_releases_only_after_observed_exit(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    task = tasks.create("cooperative")
    entered = threading.Event()

    def runner(task, scope):
        del task
        entered.set()
        while not scope.cancellation.cancelled:
            scope.cancellation._event.wait(0.005)
        return "stopped"

    worker = AutonomousWorker("w", tasks, runner, WorkerPolicy(max_runtime_seconds=2))
    worker.start()
    result: list[str] = []
    step_thread = threading.Thread(target=lambda: result.append(worker.step()))
    step_thread.start()
    assert entered.wait(1)
    worker.cancel()
    step_thread.join(1)

    assert result == ["cancelled"]
    saved = tasks.get(task.id)
    assert saved.status == "cancelled"
    assert saved.owner is None and saved.lease_until is None and not saved.execution_active


class _FakeHardHandle:
    def __init__(self) -> None:
        self.alive = True
        self.terminated = threading.Event()
        self.killed = threading.Event()
        self.closed = False

    def is_alive(self) -> bool:
        return self.alive

    def wait(self, timeout: float) -> bool:
        del timeout
        if self.killed.is_set():
            self.alive = False
        return not self.alive

    def terminate(self) -> None:
        self.terminated.set()

    def kill(self) -> None:
        self.killed.set()

    def result(self) -> str:
        return "hard result"

    def close(self) -> None:
        self.closed = True


class _FakeHardRunner:
    def __init__(self, handle: _FakeHardHandle) -> None:
        self.handle = handle

    def start(self, task, scope):
        del task, scope
        return self.handle


def test_hard_runner_terminates_then_kills_before_releasing_lease(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    task = tasks.create("hard", effects=frozenset({"process"}))
    handle = _FakeHardHandle()
    worker = AutonomousWorker(
        "w", tasks, _FakeHardRunner(handle),
        WorkerPolicy(max_runtime_seconds=0.01, cancellation_grace_seconds=0.01),
        runner_mode=RunnerMode.PROCESS,
    )
    worker.start()

    assert worker.step() == "timeout"
    assert handle.terminated.is_set() and handle.killed.is_set() and handle.closed
    saved = tasks.get(task.id)
    assert saved.status == "cancelled" and saved.owner is None and saved.lease_until is None


def test_side_effecting_deadline_rejects_cooperative_mode(tmp_path: Path) -> None:
    for effect in ("write", "shell", "network"):
        root = tmp_path / effect
        tasks = TaskStore(root)
        task = tasks.create(effect, effects=frozenset({effect}))
        if effect == "write":
            task.worktree_id = "wt"
            tasks.save(task)
        worker = AutonomousWorker("w", tasks, lambda task, scope: "unsafe")
        worker.start()
        assert worker.step() == "runner_mode_required"
        saved = tasks.get(task.id)
        assert saved.status == "blocked" and "hard-cancellable" in (saved.result or "")


def test_persisted_cancelling_and_stuck_tasks_are_not_reclaimed(tmp_path: Path) -> None:
    tasks = TaskStore(tmp_path)
    for status in ("cancelling", "stuck"):
        task = tasks.create(status)
        claimed = tasks.claim(task.id, "lost", lease_seconds=-1)
        assert claimed is not None
        tasks.transition(
            task.id, owner="lost", execution_id=claimed.execution_id or "",
            from_statuses=frozenset({"in_progress"}),
            status="cancelling", result="requires reconciliation", execution_active=True,
        )
        if status == "stuck":
            tasks.transition(
                task.id, owner="lost", execution_id=claimed.execution_id or "",
                from_statuses=frozenset({"cancelling"}), status="stuck",
                result="requires reconciliation", execution_active=True,
            )
    worker = AutonomousWorker("new", tasks, lambda task, scope: "duplicate")
    worker.start()
    assert worker.step() == "idle"
