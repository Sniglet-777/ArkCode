import subprocess
from pathlib import Path

import pytest

from code_agent_harness.environment.worktree import WorktreeManager
from code_agent_harness.persistence.worktree_store import WorktreeStore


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
