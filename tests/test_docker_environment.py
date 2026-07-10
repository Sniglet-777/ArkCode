import threading
import time
from pathlib import Path

from code_agent_harness.environment.base import ProcessResult
from code_agent_harness.environment.docker import DockerEnvironment, DockerProcessRunner
from code_agent_harness.environment.docker_client import (
    DockerCLIClient,
    DockerClient,
    DockerCommandBuilder,
)
from code_agent_harness.environment.health import SandboxHealthCheck
from code_agent_harness.environment.sandbox_config import SandboxConfig


class RecordingDockerClient(DockerClient):
    def __init__(self) -> None:
        self.commands: list[list[str]] = []
        self.available = True

    def run(self, args: list[str], timeout: int | None = None) -> ProcessResult:
        self.commands.append(args)
        if args[:2] == ["exec", "sandbox-test"]:
            return ProcessResult(0, "ok\n", "")
        return ProcessResult(0, "container-id\n", "")


class MissingDockerClient(DockerClient):
    def run(self, args: list[str], timeout: int | None = None) -> ProcessResult:
        return ProcessResult(127, "", "docker executable not found")


class SlowStartDockerClient(DockerClient):
    def __init__(self) -> None:
        self.commands: list[list[str]] = []
        self._lock = threading.Lock()

    def run(self, args: list[str], timeout: int | None = None) -> ProcessResult:
        with self._lock:
            self.commands.append(args)
        if args[:1] == ["run"]:
            time.sleep(0.05)
            return ProcessResult(0, "container-id\n", "")
        if args[:2] == ["exec", "sandbox-test"]:
            return ProcessResult(0, "ok\n", "")
        return ProcessResult(0, "ok\n", "")


def test_docker_command_builder_includes_isolation_flags(tmp_path: Path) -> None:
    config = SandboxConfig(mode="docker")
    args = DockerCommandBuilder(config, "sandbox-test", tmp_path).build_run()

    assert args[:2] == ["run", "-d"]
    assert "--network" in args
    assert "none" in args
    assert "--memory" in args
    assert "512m" in args
    assert "--cpus" in args
    assert "1.0" in args
    assert "--pids-limit" in args
    assert "128" in args
    assert "--cap-drop" in args
    assert "ALL" in args
    assert "--security-opt" in args
    assert "no-new-privileges" in args
    assert "--user" in args
    assert "1000:1000" in args
    assert "python:3.11-slim" in args


def test_docker_cli_client_uses_configured_command_prefix(monkeypatch) -> None:
    monkeypatch.setenv("HARNESS_DOCKER_COMMAND", "sudo docker")

    client = DockerCLIClient()

    assert client.command == ["sudo", "docker"]


def test_docker_command_builder_uses_runsc_runtime_when_configured(tmp_path: Path) -> None:
    config = SandboxConfig(mode="docker", runtime="runsc")
    args = DockerCommandBuilder(config, "sandbox-test", tmp_path).build_run()

    assert "--runtime" in args
    assert "runsc" in args


def test_docker_process_runner_executes_command_in_container(tmp_path: Path) -> None:
    client = RecordingDockerClient()
    runner = DockerProcessRunner(
        tmp_path,
        SandboxConfig(mode="docker"),
        client=client,
        container_name="sandbox-test",
    )

    result = runner.run("pwd", timeout=5)

    assert result.exit_code == 0
    assert result.stdout == "ok\n"
    assert ["exec", "sandbox-test", "sh", "-lc", "pwd"] in client.commands


def test_docker_process_runner_starts_container_once_under_concurrency(tmp_path: Path) -> None:
    client = SlowStartDockerClient()
    runner = DockerProcessRunner(
        tmp_path,
        SandboxConfig(mode="docker"),
        client=client,
        container_name="sandbox-test",
    )

    threads = [threading.Thread(target=runner.run, args=("pwd",)) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    run_commands = [command for command in client.commands if command[:1] == ["run"]]
    assert len(run_commands) == 1


def test_docker_process_runner_one_shot_uses_run_rm_not_exec(tmp_path: Path) -> None:
    client = RecordingDockerClient()
    runner = DockerProcessRunner(
        tmp_path,
        SandboxConfig(mode="docker", keep_alive=False),
        client=client,
        container_name="sandbox-test",
    )

    result = runner.run("pwd", timeout=5)

    assert result.exit_code == 0
    assert any(command[:2] == ["run", "--rm"] for command in client.commands)
    assert not any(command[:2] == ["exec", "sandbox-test"] for command in client.commands)


def test_docker_process_runner_reports_missing_docker_clearly(tmp_path: Path) -> None:
    runner = DockerProcessRunner(
        tmp_path,
        SandboxConfig(mode="docker"),
        client=MissingDockerClient(),
        container_name="sandbox-test",
    )

    result = runner.run("pwd", timeout=5)

    assert result.exit_code == 127
    assert "Docker sandbox unavailable" in result.stderr
    assert "docker executable not found" in result.stderr


def test_docker_environment_keeps_file_operations_on_workspace(tmp_path: Path) -> None:
    env = DockerEnvironment(
        tmp_path,
        SandboxConfig(mode="docker"),
        client=RecordingDockerClient(),
        container_name="sandbox-test",
    )

    env.write_text("a.txt", "hello")

    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "hello"
    assert env.read_text("a.txt") == "hello"


def test_health_check_reports_docker_cli_failure() -> None:
    health = SandboxHealthCheck(MissingDockerClient())

    result = health.check()

    assert result.ok is False
    assert "Docker sandbox unavailable" in result.message
