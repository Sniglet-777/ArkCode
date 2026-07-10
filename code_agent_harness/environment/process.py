from __future__ import annotations

import subprocess
from pathlib import Path

from code_agent_harness.environment.base import ProcessResult


class ProcessRunner:
    def __init__(self, workspace: Path, max_output_chars: int = 50_000) -> None:
        self.workspace = workspace
        self.max_output_chars = max_output_chars

    def run(self, command: str, timeout: int = 120) -> ProcessResult:
        try:
            result = subprocess.run(
                command,
                cwd=self.workspace,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            return ProcessResult(
                exit_code=result.returncode,
                stdout=result.stdout[: self.max_output_chars],
                stderr=result.stderr[: self.max_output_chars],
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout if isinstance(exc.stdout, str) else ""
            stderr = exc.stderr if isinstance(exc.stderr, str) else ""
            return ProcessResult(
                exit_code=124,
                stdout=stdout[: self.max_output_chars],
                stderr=stderr[: self.max_output_chars] or "Command timed out.",
                timed_out=True,
            )

