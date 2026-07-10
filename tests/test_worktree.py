from pathlib import Path

import pytest

from code_agent_harness.environment.worktree import WorktreeManager
from code_agent_harness.persistence.worktree_store import WorktreeStore


def test_worktree_name_validation(tmp_path: Path) -> None:
    manager = WorktreeManager(tmp_path, tmp_path / "trees", WorktreeStore(tmp_path))
    with pytest.raises(ValueError):
        manager.create("../escape", "task", "owner")
