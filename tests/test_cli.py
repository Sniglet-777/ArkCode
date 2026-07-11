from pathlib import Path

import pytest

from code_agent_harness.cli import build_loop, main, render_command
from code_agent_harness.environment.base import ProcessResult
from code_agent_harness.environment.docker import DockerEnvironment
from code_agent_harness.llm.fake_client import FakeLLMClient


def test_test_suite_forces_fake_provider(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "must-not-select-provider")

    loop = build_loop(tmp_path)

    assert isinstance(loop.llm, FakeLLMClient)


def test_slash_commands_render_runtime_state(tmp_path: Path) -> None:
    loop = build_loop(tmp_path)

    assert "read_file" in (render_command(loop, "/tools") or "")
    hooks_output = render_command(loop, "/hooks") or ""
    assert "UserPromptSubmit:*" in hooks_output
    assert "PreToolUse:*" in hooks_output
    assert "PostToolUse:*" in hooks_output
    assert "Stop:*" in hooks_output
    assert render_command(loop, "/jobs") == "No background jobs."
    assert render_command(loop, "/mcp") == "No MCP servers connected."
    assert "path=" in (render_command(loop, "/memory") or "")


def test_unknown_slash_command_does_not_hit_agent_loop(tmp_path: Path) -> None:
    loop = build_loop(tmp_path)
    output = render_command(loop, "/does-not-exist")

    assert output == "Unknown command: /does-not-exist. Type /help."
    assert isinstance(loop.llm, FakeLLMClient)
    assert loop.llm.requests == []


def test_mcp_connect_mock_registers_dynamic_tool(tmp_path: Path) -> None:
    loop = build_loop(tmp_path)

    output = render_command(loop, "/mcp connect mock")

    assert "mcp__mock__echo" in (output or "")
    assert "mcp__mock__echo" in loop.registry.names()


def test_build_loop_uses_docker_environment_when_configured(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("HARNESS_SANDBOX", "docker")
    monkeypatch.setenv("HARNESS_SANDBOX_NETWORK", "none")

    loop = build_loop(tmp_path)

    assert isinstance(loop.dispatcher.context.environment, DockerEnvironment)
    events = loop.transcript.read_events()
    sandbox_events = [event for event in events if event.type == "sandbox_metadata"]
    assert sandbox_events
    assert sandbox_events[0].payload["mode"] == "docker"
    assert sandbox_events[0].payload["network"] == "none"


class ClosableFakeEnvironment:
    def __init__(self) -> None:
        self.closed = False
        self.workspace = Path(".")

    def resolve_path(self, path: str) -> Path:
        return Path(path)

    def read_text(self, path: str, limit: int | None = None) -> str:
        return ""

    def write_text(self, path: str, content: str) -> None:
        return None

    def list_files(self) -> list[str]:
        return []

    def search_text(self, pattern: str) -> list[str]:
        return []

    def run_process(self, command: str, timeout: int = 120) -> ProcessResult:
        return ProcessResult(0, "", "")

    def close(self) -> None:
        self.closed = True


def test_main_closes_environment_on_exit(monkeypatch) -> None:
    environment = ClosableFakeEnvironment()
    loop = build_loop(Path("."))
    loop.dispatcher.context.environment = environment
    inputs = iter(["/exit"])

    monkeypatch.setattr("code_agent_harness.cli.build_loop", lambda: loop)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("builtins.print", lambda *args: None)

    main()

    assert environment.closed is True
