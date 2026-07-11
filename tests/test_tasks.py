from __future__ import annotations

import threading
from pathlib import Path

import pytest

from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.tasks.store import TaskStore, VersionConflict
from code_agent_harness.tools.base import ToolContext
from code_agent_harness.tools.builtin.task_state import TaskUpdateTool


def _task_context(tmp_path: Path, store: TaskStore) -> ToolContext:
    return ToolContext(LocalEnvironment(tmp_path), task_store=store)


def test_atomic_task_claim_has_single_owner(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    task = store.create("race")
    barrier = threading.Barrier(3)
    owners: list[str] = []

    def claim(owner: str) -> None:
        barrier.wait()
        result = store.claim(task.id, owner)
        if result is not None:
            owners.append(owner)

    threads = [threading.Thread(target=claim, args=(owner,)) for owner in ("a", "b")]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join()

    assert len(owners) == 1
    assert store.get(task.id).owner == owners[0]


def test_only_owner_can_renew_lease(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    task = store.create("lease")
    claimed = store.claim(task.id, "owner", lease_seconds=1)

    assert claimed is not None
    renewed = store.renew(task.id, "owner", lease_seconds=20)
    assert renewed.lease_until is not None
    assert renewed.version > claimed.version


def test_task_effects_are_explicit_and_validated(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    legacy_wording = store.create("legacy", "write source")
    explicit = store.create("writer", effects=frozenset({"write"}))

    assert legacy_wording.effects == frozenset()
    assert explicit.effects == frozenset({"write"})
    with pytest.raises(ValueError, match="unsupported"):
        store.create("bad", effects=frozenset({"admin"}))


def test_expired_lease_does_not_reclaim_confirmed_active_execution(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    task = store.create("active")
    claimed = store.claim(task.id, "first", lease_seconds=-1)

    assert claimed is not None and claimed.execution_active
    assert store.claim(task.id, "second") is None
    saved = store.get(task.id)
    assert saved.owner == "first" and saved.status == "in_progress"


@pytest.mark.parametrize(
    ("initial", "requested"),
    [
        ("in_progress", "completed"),
        ("cancelling", "pending"),
        ("stuck", "completed"),
        ("completed", "in_progress"),
    ],
)
def test_task_update_cannot_modify_runtime_lifecycle(
    tmp_path: Path, initial: str, requested: str
) -> None:
    store = TaskStore(tmp_path)
    task = store.create(initial)
    claimed = store.claim(task.id, "worker-A", lease_seconds=30)
    assert claimed is not None and claimed.execution_id is not None
    if initial == "cancelling":
        store.transition(
            task.id, owner="worker-A", execution_id=claimed.execution_id,
            from_statuses=frozenset({"in_progress"}), status="cancelling",
        )
    elif initial == "stuck":
        store.transition(
            task.id, owner="worker-A", execution_id=claimed.execution_id,
            from_statuses=frozenset({"in_progress"}), status="cancelling",
        )
        store.transition(
            task.id, owner="worker-A", execution_id=claimed.execution_id,
            from_statuses=frozenset({"cancelling"}), status="stuck",
        )
    elif initial == "completed":
        store.transition(
            task.id, owner="worker-A", execution_id=claimed.execution_id,
            from_statuses=frozenset({"in_progress"}), status="completed",
            execution_active=False, release=True,
        )
    before = store.get(task.id)

    result = TaskUpdateTool().run(
        {"task_id": task.id, "status": requested}, _task_context(tmp_path, store)
    )

    after = store.get(task.id)
    assert not result.ok and result.metadata["error_code"] == "lifecycle_field_protected"
    assert after.status == before.status
    assert after.owner == before.owner
    assert after.lease_until == before.lease_until
    assert after.execution_active == before.execution_active
    assert after.execution_id == before.execution_id


def test_task_update_still_updates_metadata(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    task = store.create("old", "before")

    result = TaskUpdateTool().run(
        {
            "task_id": task.id,
            "title": "new",
            "description": "after",
            "effects": ["read"],
        },
        _task_context(tmp_path, store),
    )

    saved = store.get(task.id)
    assert result.ok
    assert (saved.title, saved.description, saved.effects) == (
        "new", "after", frozenset({"read"})
    )


def test_late_execution_cannot_complete_reclaimed_task(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    task = store.create("late")
    first = store.claim(task.id, "worker-A", lease_seconds=-1)
    assert first is not None and first.execution_id is not None
    inactive = store.get(task.id)
    inactive.execution_active = False
    store.save(inactive)
    second = store.claim(task.id, "worker-A", lease_seconds=30)
    assert second is not None and second.execution_id is not None
    assert second.execution_id != first.execution_id

    with pytest.raises(VersionConflict):
        store.transition(
            task.id, owner="worker-A", execution_id=first.execution_id,
            from_statuses=frozenset({"in_progress"}), status="completed",
            execution_active=False, release=True,
        )

    current = store.get(task.id)
    assert current.status == "in_progress" and current.owner == "worker-A"
    assert current.lease_until == second.lease_until
    assert current.execution_active and current.execution_id == second.execution_id


def test_runtime_lifecycle_transition_rules_and_execution_identity(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)

    completed = store.create("complete")
    complete_claim = store.claim(completed.id, "worker")
    assert complete_claim is not None and complete_claim.execution_id is not None
    saved = store.transition(
        completed.id, owner="worker", execution_id=complete_claim.execution_id,
        from_statuses=frozenset({"in_progress"}), status="completed",
        execution_active=False, release=True,
    )
    assert saved.status == "completed" and saved.owner is None

    cancelled = store.create("cancel")
    cancel_claim = store.claim(cancelled.id, "worker")
    assert cancel_claim is not None and cancel_claim.execution_id is not None
    store.transition(
        cancelled.id, owner="worker", execution_id=cancel_claim.execution_id,
        from_statuses=frozenset({"in_progress"}), status="cancelling",
    )
    saved = store.transition(
        cancelled.id, owner="worker", execution_id=cancel_claim.execution_id,
        from_statuses=frozenset({"cancelling"}), status="cancelled",
        execution_active=False, release=True,
    )
    assert saved.status == "cancelled" and saved.owner is None

    stuck = store.create("stuck")
    stuck_claim = store.claim(stuck.id, "worker")
    assert stuck_claim is not None and stuck_claim.execution_id is not None
    store.transition(
        stuck.id, owner="worker", execution_id=stuck_claim.execution_id,
        from_statuses=frozenset({"in_progress"}), status="cancelling",
    )
    saved = store.transition(
        stuck.id, owner="worker", execution_id=stuck_claim.execution_id,
        from_statuses=frozenset({"cancelling"}), status="stuck",
    )
    assert saved.status == "stuck" and saved.execution_active

    with pytest.raises(VersionConflict, match="Illegal"):
        store.transition(
            stuck.id, owner="worker", execution_id=stuck_claim.execution_id,
            from_statuses=frozenset({"stuck"}), status="completed",
        )
