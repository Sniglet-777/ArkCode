from __future__ import annotations

from typing import Any

from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult


class ReadFileTool:
    effect = ToolEffect.READ
    name = "read_file"
    description = "Read a text file from the workspace."
    input_schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}, "limit": {"type": "integer"}},
        "required": ["path"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        path = str(tool_input["path"])
        limit = tool_input.get("limit")
        text = ctx.environment.read_text(path, limit=int(limit) if limit is not None else None)
        return ToolResult(True, text or "(empty file)", {"path": path})


class WriteFileTool:
    effect = ToolEffect.WRITE
    name = "write_file"
    description = "Write a text file inside the workspace."
    input_schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
        "required": ["path", "content"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        path = str(tool_input["path"])
        content = str(tool_input["content"])
        ctx.environment.write_text(path, content)
        return ToolResult(True, f"Wrote {len(content)} bytes to {path}", {"path": path})


class ListFilesTool:
    effect = ToolEffect.READ
    name = "list_files"
    description = "List files in the workspace."
    input_schema = {"type": "object", "properties": {}}

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        files = ctx.environment.list_files()
        return ToolResult(True, "\n".join(files) if files else "(no files)", {"count": len(files)})
