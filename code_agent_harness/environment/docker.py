from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path

from code_agent_harness.environment.base import ProcessResult
from code_agent_harness.environment.docker_client import (
    DockerCLIClient,
    DockerClient,
    DockerCommandBuilder,
)
from code_agent_harness.environment.health import SandboxHealthCheck
from code_agent_harness.environment.sandbox_config import SandboxConfig
from code_agent_harness.environment.transaction import ChangeSet
from code_agent_harness.environment.workspace import WorkspacePathResolver


class DockerProcessRunner:
    def __init__(
        self,
        workspace: Path,
        config: SandboxConfig,
        *,
        client: DockerClient | None = None,
        container_name: str | None = None,
        max_output_chars: int = 50_000,
    ) -> None:
        self.workspace = workspace.resolve()
        self.config = config
        self.client = client or DockerCLIClient(max_output_chars=max_output_chars)
        self.container_name = container_name or f"code-agent-harness-{uuid.uuid4().hex[:12]}"
        self.max_output_chars = max_output_chars
        self._builder = DockerCommandBuilder(config, self.container_name, self.workspace)
        self._started = False
        self._health_error: str | None = None
        self._lifecycle_lock = threading.Lock()
        self._active = False

    def run(self, command: str, timeout: int = 120) -> ProcessResult:
        if not self.config.keep_alive:
            return self._run_once(command, timeout)

        startup = self._ensure_started()
        if startup is not None:
            return startup
        self._active = True
        try:
            result = self.client.run(self._builder.build_exec(command), timeout=timeout)
        finally:
            self._active = False
        return ProcessResult(
            exit_code=result.exit_code,
            stdout=result.stdout[: self.max_output_chars],
            stderr=result.stderr[: self.max_output_chars],
            timed_out=result.timed_out,
        )

    def stop(self) -> None:
        with self._lifecycle_lock:
            if self._started or self._active:
                self.client.run(self._builder.build_remove(), timeout=10)
                self._started = False

    def _ensure_started(self) -> ProcessResult | None:
        with self._lifecycle_lock:
            if self._started:
                return None
            if self._health_error is not None:
                return ProcessResult(127, "", self._health_error)

            health = SandboxHealthCheck(self.client).check()
            if not health.ok:
                self._health_error = health.message
                return ProcessResult(127, "", health.message)

            result = self.client.run(self._builder.build_run(), timeout=30)
            if result.exit_code != 0:
                detail = (
                    result.stderr.strip()
                    or result.stdout.strip()
                    or "failed to start container"
                )
                message = f"Docker sandbox unavailable: {detail}"
                self._health_error = message
                return ProcessResult(result.exit_code, "", message)

            self._started = True
            return None

    def _run_once(self, command: str, timeout: int) -> ProcessResult:
        health = SandboxHealthCheck(self.client).check()
        if not health.ok:
            return ProcessResult(127, "", health.message)
        self._active = True
        try:
            result = self.client.run(self._builder.build_run_once(command), timeout=timeout)
        finally:
            self._active = False
        return ProcessResult(
            exit_code=result.exit_code,
            stdout=result.stdout[: self.max_output_chars],
            stderr=result.stderr[: self.max_output_chars],
            timed_out=result.timed_out,
        )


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


class DockerEnvironment:
    def __init__(
        self,
        workspace: Path,
        config: SandboxConfig,
        *,
        client: DockerClient | None = None,
        container_name: str | None = None,
        max_output_chars: int = 50_000,
    ) -> None:
        self.workspace = workspace.resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.config = config
        self._resolver = WorkspacePathResolver(self.workspace)
        self._runner = DockerProcessRunner(
            self.workspace,
            config,
            client=client,
            container_name=container_name,
            max_output_chars=max_output_chars,
        )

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
        if cancellation.is_set():
            return ProcessResult(130, "", "Command cancelled.")
        result_box: list[ProcessResult] = []

        def run() -> None:
            result_box.append(self._runner.run(command, timeout=timeout))

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        deadline = time.monotonic() + timeout
        while worker.is_alive() and not cancellation.is_set():
            worker.join(min(0.05, max(0.0, deadline - time.monotonic())))
            if time.monotonic() >= deadline:
                break
        if worker.is_alive() or cancellation.is_set():
            self._runner.stop()
            worker.join(1)
            return ProcessResult(130, "", "Command cancelled.")
        return result_box[0]

    def close(self) -> None:
        self._runner.stop()
