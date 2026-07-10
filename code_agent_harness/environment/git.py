from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GitResult:
    returncode: int
    stdout: str
    stderr: str


class GitRunner:
    def __init__(self, repository: Path, executable: str = "git") -> None:
        self.repository = repository.resolve()
        self.executable = executable

    def run(self, *args: str, check: bool = True) -> GitResult:
        result = subprocess.run(
            [self.executable, "-C", str(self.repository), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        value = GitResult(result.returncode, result.stdout.strip(), result.stderr.strip())
        if check and value.returncode != 0:
            raise RuntimeError(value.stderr or value.stdout or "git command failed")
        return value
