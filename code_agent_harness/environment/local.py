from __future__ import annotations

import threading
from pathlib import Path

from code_agent_harness.environment.base import ProcessResult
from code_agent_harness.environment.process import ProcessRunner
from code_agent_harness.environment.transaction import ChangeSet
from code_agent_harness.environment.workspace import WorkspacePathResolver

_EXCLUDED_DIRS: set[str] = {
    "node_modules",
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    ".ruff_cache",
    ".next",
    ".mypy_cache",
    ".pytest_cache",
    ".eggs",
    "egg-info",
    ".tox",
    ".nox",
    ".harness",
}


class LocalEnvironment:
    def __init__(self, workspace: Path, max_output_chars: int = 50_000) -> None:
        self.workspace = workspace.resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self._resolver = WorkspacePathResolver(self.workspace)
        self._runner = ProcessRunner(self.workspace, max_output_chars=max_output_chars)

    def resolve_path(self, path: str) -> Path:
        return self._resolver.resolve(path)

    def read_text(self, path: str, limit: int | None = None) -> str:
        text = self.resolve_path(path).read_text(encoding="utf-8")
        return text[:limit] if limit is not None else text

    def write_text(self, path: str, content: str) -> None:
        target = self.resolve_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def begin_change_set(self) -> ChangeSet:
        return ChangeSet(self.workspace)

    def list_files(self) -> list[str]:
        result: list[str] = []
        for path in sorted(self.workspace.rglob("*")):
            try:
                if not path.is_file():
                    continue
            except OSError:
                continue
            # 跳过常见噪音目录
            if _EXCLUDED_DIRS & set(path.parts):
                continue
            result.append(str(path.relative_to(self.workspace)))
        return result

    def search_text(self, pattern: str) -> list[str]:
        matches: list[str] = []
        for path in sorted(self.workspace.rglob("*")):
            try:
                is_file = path.is_file()
            except OSError:
                continue
            if not is_file:
                continue
            if _EXCLUDED_DIRS & set(path.parts):
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
                for index, line in enumerate(lines, start=1):
                    if pattern in line:
                        rel = path.relative_to(self.workspace)
                        matches.append(f"{rel}:{index}:{line.strip()}")
            except UnicodeDecodeError:
                continue
        return matches

    def run_process(self, command: str, timeout: int = 120) -> ProcessResult:
        return self._runner.run(command, timeout=timeout)

    def run_process_cancellable(
        self, command: str, timeout: int, cancellation: threading.Event
    ) -> ProcessResult:
        return self._runner.run_cancellable(command, timeout, cancellation)
