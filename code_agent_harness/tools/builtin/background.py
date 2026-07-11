from __future__ import annotations

from typing import Any

from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult


class BackgroundRunTool:
    effect = ToolEffect.PROCESS
    name = "background_run"
    description = "Run a shell command in the background."
    input_schema = {
        "type": "object",
        "properties": {"command": {"type": "string"}, "timeout": {"type": "integer"}},
        "required": ["command"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if ctx.background is None:
            return ToolResult(False, "Background manager is not configured.")
        job = ctx.background.start(
            str(tool_input["command"]),
            timeout=int(tool_input.get("timeout", 120)),
        )
        return ToolResult(True, job.id, {"job_id": job.id})


class BackgroundCheckTool:
    effect = ToolEffect.READ
    name = "background_check"
    description = "Check a background job status."
    input_schema = {
        "type": "object",
        "properties": {"job_id": {"type": "string"}},
        "required": ["job_id"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if ctx.background is None:
            return ToolResult(False, "Background manager is not configured.")
        job = ctx.background.check(str(tool_input["job_id"]))
        if job is None:
            return ToolResult(False, "Unknown background job.")
        return ToolResult(
            True,
            job.status.value,
            {"job_id": job.id, "result_path": job.result_path},
        )
