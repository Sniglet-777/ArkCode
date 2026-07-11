from pathlib import Path

from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.hooks.payloads import HookResult, HookType
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.tools.base import ToolContext
from code_agent_harness.tools.builtin import register_builtin_tools
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def test_pre_tool_hook_can_block_tool(tmp_path: Path) -> None:
    registry = ToolRegistry()
    registry.register_many(register_builtin_tools())
    hooks = HookManager()
    hooks.register(HookType.PRE_TOOL_USE, "read_file", lambda payload: HookResult(False, "blocked"))
    dispatcher = ToolDispatcher(
        registry,
        ToolContext(LocalEnvironment(tmp_path)),
        PolicyEngine(tmp_path),
        hooks,
    )

    from code_agent_harness.runtime.execution_scope import ExecutionScope
    scope = ExecutionScope("s", "a", tmp_path, frozenset({"read"}), 10, 10)
    result = dispatcher.dispatch("read_file", {"path": "x.txt"}, scope)

    assert result.ok is False
    assert result.content == "blocked"
