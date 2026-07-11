from __future__ import annotations

from typing import Any

from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult


class EditFileTool:
    effect = ToolEffect.WRITE
    name = "edit_file"
    description = "Replace one exact text span in a workspace file."
    input_schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "old_text": {"type": "string"},
            "new_text": {"type": "string"},
        },
        "required": ["path", "old_text", "new_text"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        path = str(tool_input["path"])
        old_text = str(tool_input["old_text"])
        new_text = str(tool_input["new_text"])
        content = ctx.environment.read_text(path)
        if old_text not in content:
            return ToolResult(False, f"Text not found in {path}", {"path": path})
        ctx.environment.write_text(path, content.replace(old_text, new_text, 1))
        return ToolResult(True, f"Edited {path}", {"path": path})
