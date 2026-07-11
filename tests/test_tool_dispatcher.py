from pathlib import Path

from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.runtime.execution_scope import ExecutionScope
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


def scope(tmp_path: Path, capabilities: frozenset[str] | None = None) -> ExecutionScope:
    return ExecutionScope("s", "a", tmp_path, capabilities or frozenset({"read"}), 10, 10)


def test_dispatcher_executes_read_file(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("abc", encoding="utf-8")
    result = build_dispatcher(tmp_path).dispatch("read_file", {"path": "a.txt"}, scope(tmp_path))

    assert result.ok is True
    assert result.content == "abc"


def test_dispatcher_handles_unknown_tool(tmp_path: Path) -> None:
    result = build_dispatcher(tmp_path).dispatch("missing", {}, scope(tmp_path))

    assert result.ok is False
    assert "Unknown tool" in result.content


def test_dispatcher_denies_write_for_read_only_scope(tmp_path: Path) -> None:
    result = build_dispatcher(tmp_path).dispatch(
        "write_file", {"path": "denied.txt", "content": "bad"}, scope(tmp_path)
    )

    assert not result.ok
    assert result.metadata["error_code"] == "scope_capability_denied"
    assert not (tmp_path / "denied.txt").exists()


def test_dispatcher_requires_scope(tmp_path: Path) -> None:
    dispatcher = build_dispatcher(tmp_path)
    try:
        dispatcher.dispatch("read_file", {"path": "a.txt"})  # type: ignore[call-arg]
    except TypeError:
        pass
    else:
        raise AssertionError("dispatch must fail closed without a scope")
