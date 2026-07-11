from __future__ import annotations

from typing import Any

from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult


class SearchTextTool:
    effect = ToolEffect.READ
    name = "search_text"
    description = "Search for literal text in workspace files."
    input_schema = {
        "type": "object",
        "properties": {"pattern": {"type": "string"}},
        "required": ["pattern"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        pattern = str(tool_input["pattern"])
        matches = ctx.environment.search_text(pattern)
        content = "\n".join(matches) if matches else "(no matches)"
        return ToolResult(True, content, {"count": len(matches)})
