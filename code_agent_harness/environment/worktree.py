from __future__ import annotations

import re
import uuid
from pathlib import Path

from code_agent_harness.environment.git import GitRunner
from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.persistence.worktree_store import WorktreeRecord, WorktreeStore
from code_agent_harness.tasks.store import TaskStore


class WorktreeManager:
    _name = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

    def __init__(
        self, repository: Path, root: Path, store: WorktreeStore,
        tasks: TaskStore | None = None,
    ) -> None:
        self.repository = repository.resolve()
        self.root = root.resolve()
        self.store = store
        self.git = GitRunner(self.repository)
        self.tasks = tasks

    def create(self, name: str, task_id: str, owner: str) -> WorktreeRecord:
        if not self._name.fullmatch(name):
            raise ValueError("Invalid worktree name.")
        path = (self.root / name).resolve()
        if self.root not in path.parents or path.exists():
            raise ValueError("Unsafe or existing worktree path.")
        base = self.git.run("rev-parse", "HEAD").stdout
        branch = f"agent/{name}"
        self.git.run("worktree", "add", "-b", branch, str(path), base)
        record = WorktreeRecord(
            f"worktree_{uuid.uuid4().hex[:10]}",
            name,
            str(path),
            branch,
            task_id,
            owner,
            "active",
            base,
        )
        self.store.save(record)
        if self.tasks is not None:
            try:
                task = self.tasks.get(task_id)
                task.worktree_id = record.id
                self.tasks.save(task)
            except Exception:
                self.git.run("worktree", "remove", "--force", record.path)
                self.store.delete(record.id)
                raise
        return record

    def inspect(self, record_id: str) -> tuple[bool, int]:
        record = self.store.get(record_id)
        runner = GitRunner(Path(record.path))
        dirty = bool(runner.run("status", "--porcelain").stdout)
        ahead_text = runner.run("rev-list", "--count", f"{record.base_commit}..HEAD").stdout
        return dirty, int(ahead_text or "0")

    def remove(self, record_id: str) -> None:
        record = self.store.get(record_id)
        dirty, ahead = self.inspect(record_id)
        if dirty or ahead:
            record.state = "kept"
            self.store.save(record)
            raise RuntimeError("Worktree has dirty or unmerged changes and was kept.")
        self.git.run("worktree", "remove", record.path)
        record.state = "removed"
        self.store.save(record)

    def keep(self, record_id: str) -> None:
        record = self.store.get(record_id)
        record.state = "kept"
        self.store.save(record)

    def reconcile(self) -> list[WorktreeRecord]:
        changed: list[WorktreeRecord] = []
        for record in self.store.list():
            if record.state == "active" and not Path(record.path).exists():
                record.state = "missing"
                self.store.save(record)
                changed.append(record)
        return changed


class WorktreeEnvironment(LocalEnvironment):
    def __init__(self, record: WorktreeRecord) -> None:
        super().__init__(Path(record.path))
        self.record = record
