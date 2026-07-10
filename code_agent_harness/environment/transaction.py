from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ChangeSet:
    workspace: Path
    id: str = field(default_factory=lambda: f"change_{uuid.uuid4().hex[:10]}")
    _writes: dict[Path, str] = field(default_factory=dict)
    _before: dict[Path, bytes | None] = field(default_factory=dict)
    committed: bool = False
    rolled_back: bool = False

    def stage_text(self, relative_path: str, content: str) -> None:
        target = (self.workspace / relative_path).resolve()
        root = self.workspace.resolve()
        if target != root and root not in target.parents:
            raise ValueError(f"Path escapes workspace: {relative_path}")
        if target not in self._before:
            self._before[target] = target.read_bytes() if target.exists() else None
        self._writes[target] = content

    def commit(self) -> None:
        if self.rolled_back:
            raise RuntimeError("Cannot commit a rolled-back change set.")
        written: list[Path] = []
        try:
            for target, content in self._writes.items():
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = target.with_name(f".{target.name}.{self.id}.tmp")
                temporary.write_text(content, encoding="utf-8")
                os.replace(temporary, target)
                written.append(target)
        except Exception:
            self._restore(written)
            raise
        self.committed = True

    def rollback(self) -> None:
        self._restore(list(self._before))
        self.rolled_back = True
        self.committed = False

    def _restore(self, targets: list[Path]) -> None:
        for target in reversed(targets):
            before = self._before[target]
            if before is None:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(before)

    def diff(self) -> dict[str, tuple[str | None, str]]:
        return {
            str(path.relative_to(self.workspace)): (
                before.decode("utf-8", errors="replace") if before is not None else None,
                self._writes[path],
            )
            for path, before in self._before.items()
        }
