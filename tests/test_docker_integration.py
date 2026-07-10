from __future__ import annotations

import os
import shlex
import shutil
import uuid
from pathlib import Path

import pytest

from code_agent_harness.environment.docker import DockerEnvironment
from code_agent_harness.environment.sandbox_config import SandboxConfig


pytestmark = [pytest.mark.integration, pytest.mark.docker]


def _require_docker() -> None:
    docker_command = shlex.split(os.getenv("HARNESS_DOCKER_COMMAND", "docker"))
    executable = docker_command[0] if docker_command else "docker"
    if shutil.which(executable) is None:
        pytest.skip(f"{executable} CLI is not installed")


def _docker_environment(tmp_path: Path, *, network: str = "none") -> DockerEnvironment:
    _require_docker()
    config = SandboxConfig(
        mode="docker",
        image=os.getenv("HARNESS_SANDBOX_IMAGE", "python:3.11-slim"),
        network=network,
        user="1000:1000",
    )
    return DockerEnvironment(
        tmp_path,
        config,
        container_name=f"code-agent-harness-test-{uuid.uuid4().hex[:12]}",
        max_output_chars=1_000,
    )


def _assert_sandbox_started(result_stderr: str) -> None:
    assert "Docker sandbox unavailable" not in result_stderr


def test_docker_shell_runs_in_workspace(tmp_path: Path) -> None:
    env = _docker_environment(tmp_path)
    try:
        result = env.run_process("pwd && id -u", timeout=20)
    finally:
        env.close()

    assert result.exit_code == 0
    _assert_sandbox_started(result.stderr)
    assert "/workspace" in result.stdout
    assert "1000" in result.stdout


def test_docker_shell_writes_to_mounted_workspace(tmp_path: Path) -> None:
    env = _docker_environment(tmp_path)
    try:
        result = env.run_process("printf container > docker-created.txt", timeout=20)
    finally:
        env.close()

    assert result.exit_code == 0
    _assert_sandbox_started(result.stderr)
    assert (tmp_path / "docker-created.txt").read_text(encoding="utf-8") == "container"


def test_docker_shell_cannot_see_host_path_outside_workspace(tmp_path: Path) -> None:
    secret = tmp_path.parent / f"host-secret-{uuid.uuid4().hex}.txt"
    secret.write_text("secret", encoding="utf-8")
    env = _docker_environment(tmp_path)
    try:
        result = env.run_process(f"test -e {secret.as_posix()}", timeout=20)
    finally:
        env.close()
        secret.unlink(missing_ok=True)

    _assert_sandbox_started(result.stderr)
    assert result.exit_code != 0


def test_docker_network_is_disabled_by_default(tmp_path: Path) -> None:
    env = _docker_environment(tmp_path)
    try:
        result = env.run_process(
            "wget -q -T 2 -O - http://example.com",
            timeout=20,
        )
    finally:
        env.close()

    _assert_sandbox_started(result.stderr)
    assert result.exit_code != 0


def test_docker_timeout_and_output_truncation(tmp_path: Path) -> None:
    env = _docker_environment(tmp_path)
    try:
        timeout_result = env.run_process("sleep 5", timeout=1)
        output_result = env.run_process("yes x | head -c 5000", timeout=20)
    finally:
        env.close()

    _assert_sandbox_started(timeout_result.stderr)
    _assert_sandbox_started(output_result.stderr)
    assert timeout_result.exit_code == 124
    assert timeout_result.timed_out is True
    assert len(output_result.stdout) == 1_000
