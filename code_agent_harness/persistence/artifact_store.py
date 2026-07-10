from __future__ import annotations

import time
from pathlib import Path

from code_agent_harness.persistence.redaction import Redactor


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root / ".harness" / "artifacts"
        self.redactor = Redactor()

    def write_text(self, category: str, content: str, suffix: str = ".txt") -> Path:
        directory = self.root / category
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{int(time.time() * 1000)}{suffix}"
        path.write_text(self.redactor.redact_text(content), encoding="utf-8")
        return path
