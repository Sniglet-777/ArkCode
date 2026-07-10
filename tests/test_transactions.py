from __future__ import annotations

import os
from pathlib import Path

import pytest

from code_agent_harness.environment.transaction import ChangeSet


def test_change_set_commit_and_idempotent_rollback(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("old", encoding="utf-8")
    changes = ChangeSet(tmp_path)
    changes.stage_text("a.txt", "new")
    changes.stage_text("b.txt", "created")

    changes.commit()
    changes.rollback()
    changes.rollback()

    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "old"
    assert not (tmp_path / "b.txt").exists()


def test_second_file_failure_restores_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.txt").write_text("old-a", encoding="utf-8")
    (tmp_path / "b.txt").write_text("old-b", encoding="utf-8")
    changes = ChangeSet(tmp_path)
    changes.stage_text("a.txt", "new-a")
    changes.stage_text("b.txt", "new-b")
    real_replace = os.replace
    calls = 0

    def fail_second(source: Path, target: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("injected failure")
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", fail_second)

    with pytest.raises(OSError, match="injected"):
        changes.commit()

    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "old-a"
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "old-b"


def test_change_set_rejects_escape(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="escapes"):
        ChangeSet(tmp_path).stage_text("../outside", "bad")
