from __future__ import annotations

from pathlib import Path


class MemoryStore:
    def __init__(self, root: Path) -> None:
        self.path = root / ".harness" / "memory.md"

    def read(self) -> str:
        if not self.path.exists():
            return ""
        return self.path.read_text(encoding="utf-8")

    def write(self, content: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(content, encoding="utf-8")
