from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from code_agent_harness.environment.transaction import ChangeSet


@dataclass(frozen=True)
class ProcessResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def output(self) -> str:
        combined = (self.stdout + self.stderr).strip()
        return combined or "Command completed with no output."


class Environment(Protocol):
    workspace: Path

    def resolve_path(self, path: str) -> Path: ...

    def read_text(self, path: str, limit: int | None = None) -> str: ...

    def write_text(self, path: str, content: str) -> None: ...

    def begin_change_set(self) -> ChangeSet: ...

    def list_files(self) -> list[str]: ...

    def search_text(self, pattern: str) -> list[str]: ...

    def run_process(self, command: str, timeout: int = 120) -> ProcessResult: ...

    def run_process_cancellable(
        self, command: str, timeout: int, cancellation: threading.Event
    ) -> ProcessResult: ...
