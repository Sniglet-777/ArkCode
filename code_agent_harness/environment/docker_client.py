from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path
from typing import Protocol

from code_agent_harness.environment.base import ProcessResult
from code_agent_harness.environment.sandbox_config import SandboxConfig


class DockerClient(Protocol):
    def run(self, args: list[str], timeout: int | None = None) -> ProcessResult: ...


class DockerCLIClient:
    def __init__(self, max_output_chars: int = 50_000, command: str | None = None) -> None:
        self.max_output_chars = max_output_chars
        raw_command = command or os.getenv("HARNESS_DOCKER_COMMAND", "docker")
        self.command = shlex.split(raw_command)
        if not self.command:
            self.command = ["docker"]

    def run(self, args: list[str], timeout: int | None = None) -> ProcessResult:
        try:
            result = subprocess.run(
                [*self.command, *args],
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
        except FileNotFoundError:
            return ProcessResult(127, "", "docker executable not found")
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout if isinstance(exc.stdout, str) else ""
            stderr = exc.stderr if isinstance(exc.stderr, str) else ""
            return ProcessResult(
                exit_code=124,
                stdout=stdout[: self.max_output_chars],
                stderr=stderr[: self.max_output_chars] or "Docker command timed out.",
                timed_out=True,
            )


class DockerCommandBuilder:
    def __init__(self, config: SandboxConfig, container_name: str, workspace: Path) -> None:
        self.config = config
        self.container_name = container_name
        self.workspace = workspace.resolve()

    def build_run(self) -> list[str]:
        args = [
            "run",
            "-d",
            "--name",
            self.container_name,
            "--workdir",
            self.config.workdir,
            "--mount",
            f"type=bind,src={self.workspace},dst={self.config.workdir}",
            "--network",
            self.config.network,
            "--memory",
            self.config.memory,
            "--cpus",
            self.config.cpus,
            "--pids-limit",
            str(self.config.pids_limit),
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            self.config.user,
        ]
        if self.config.runtime != "runc":
            args.extend(["--runtime", self.config.runtime])
        args.extend([self.config.image, "sleep", "infinity"])
        return args

    def build_exec(self, command: str) -> list[str]:
        return ["exec", self.container_name, "sh", "-lc", command]

    def build_run_once(self, command: str) -> list[str]:
        args = self.build_run()
        args[1:2] = ["--rm"]
        args[-2:] = ["sh", "-lc", command]
        return args

    def build_remove(self) -> list[str]:
        return ["rm", "-f", self.container_name]
