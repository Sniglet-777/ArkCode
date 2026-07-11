import subprocess
from pathlib import Path

import pytest

from code_agent_harness.environment.worktree import WorktreeManager
from code_agent_harness.persistence.worktree_store import WorktreeStore
from code_agent_harness.tasks.store import TaskStore, VersionConflict


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_real_worktree_isolation_and_dirty_keep(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "test")
    _git(repo, "config", "user.email", "test@localhost")
    (repo / "base.txt").write_text("base", encoding="utf-8")
    _git(repo, "add", "base.txt")
    _git(repo, "commit", "-m", "base")
    manager = WorktreeManager(repo, tmp_path / "trees", WorktreeStore(repo))
    first = manager.create("one", "t1", "a")
    second = manager.create("two", "t2", "b")

    (Path(first.path) / "only-one.txt").write_text("one", encoding="utf-8")

    assert not (Path(second.path) / "only-one.txt").exists()
    with pytest.raises(RuntimeError, match="kept"):
        manager.remove(first.id)
    assert manager.store.get(first.id).state == "kept"
    manager.remove(second.id)
    assert not Path(second.path).exists()


class FailOnceWorktreeStore(WorktreeStore):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.failed = False

    def save(self, record) -> None:
        if not self.failed:
            self.failed = True
            raise OSError("record write failed")
        super().save(record)


class RejectBindingTaskStore(TaskStore):
    def save(self, task) -> None:
        if task.worktree_id is not None:
            raise VersionConflict("stale task")
        super().save(task)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "test")
    _git(repo, "config", "user.email", "test@localhost")
    (repo / "base.txt").write_text("base", encoding="utf-8")
    _git(repo, "add", "base.txt")
    _git(repo, "commit", "-m", "base")
    return repo


@pytest.mark.parametrize("failure", ["record", "task"])
def test_create_failure_compensates_git_worktree_and_branch(tmp_path: Path, failure: str) -> None:
    repo = _repo(tmp_path)
    tasks = RejectBindingTaskStore(repo) if failure == "task" else TaskStore(repo)
    task = tasks.create("bind")
    store = FailOnceWorktreeStore(repo) if failure == "record" else WorktreeStore(repo)
    manager = WorktreeManager(repo, tmp_path / "trees", store, tasks)

    with pytest.raises((OSError, VersionConflict)):
        manager.create("broken", task.id, "worker")

    assert not (tmp_path / "trees" / "broken").exists()
    branches = subprocess.run(
        ["git", "-C", str(repo), "branch", "--list", "agent/broken"],
        check=True, capture_output=True, text=True,
    ).stdout
    assert branches.strip() == ""


def test_remove_and_reconcile_clear_task_binding(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    tasks = TaskStore(repo)
    manager = WorktreeManager(
        repo, tmp_path / "trees", WorktreeStore(repo), tasks
    )
    first_task = tasks.create("remove")
    first = manager.create("remove", first_task.id, "a")
    manager.remove(first.id)
    assert tasks.get(first_task.id).worktree_id is None

    second_task = tasks.create("missing")
    second = manager.create("missing", second_task.id, "b")
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "remove", "--force", second.path], check=True
    )
    manager.reconcile()
    assert tasks.get(second_task.id).worktree_id is None
