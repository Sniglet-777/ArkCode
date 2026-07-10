from pathlib import Path

from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.tools.base import ToolContext
from code_agent_harness.tools.builtin import register_builtin_tools
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def build_dispatcher(tmp_path: Path) -> ToolDispatcher:
    registry = ToolRegistry()
    registry.register_many(register_builtin_tools())
    return ToolDispatcher(
        registry,
        ToolContext(LocalEnvironment(tmp_path)),
        PolicyEngine(tmp_path),
        HookManager(),
    )


def test_dispatcher_executes_read_file(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("abc", encoding="utf-8")
    result = build_dispatcher(tmp_path).dispatch("read_file", {"path": "a.txt"})

    assert result.ok is True
    assert result.content == "abc"


def test_dispatcher_handles_unknown_tool(tmp_path: Path) -> None:
    result = build_dispatcher(tmp_path).dispatch("missing", {})

    assert result.ok is False
    assert "Unknown tool" in result.content
