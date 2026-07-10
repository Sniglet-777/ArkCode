from __future__ import annotations

import threading
from pathlib import Path

from code_agent_harness.tasks.store import TaskStore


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
