from __future__ import annotations

from typing import Any

from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult


class RunShellTool:
    effect = ToolEffect.PROCESS
    name = "run_shell"
    description = "Run a shell command in the workspace."
    input_schema = {
        "type": "object",
        "properties": {"command": {"type": "string"}, "timeout": {"type": "integer"}},
        "required": ["command"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        command = str(tool_input["command"])
        timeout = int(tool_input.get("timeout", 120))
        result = ctx.environment.run_process(command, timeout=timeout)
        return ToolResult(
            ok=result.exit_code == 0,
            content=result.output,
            metadata={"exit_code": result.exit_code, "timed_out": result.timed_out},
        )
