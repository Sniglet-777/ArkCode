from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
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

    def run_cancellable(
        self, command: str, timeout: int, cancellation: threading.Event
    ) -> ProcessResult:
        process = subprocess.Popen(
            command,
            cwd=self.workspace,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        deadline = time.monotonic() + timeout
        cancelled = False
        timed_out = False
        while process.poll() is None:
            cancelled = cancellation.wait(0.05)
            timed_out = time.monotonic() >= deadline
            if cancelled or timed_out:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                break
        stdout, stderr = process.communicate()
        if cancelled:
            return ProcessResult(130, stdout, stderr or "Command cancelled.")
        if timed_out:
            return ProcessResult(124, stdout, stderr or "Command timed out.", timed_out=True)
        return ProcessResult(
            process.returncode,
            stdout[: self.max_output_chars],
            stderr[: self.max_output_chars],
        )
