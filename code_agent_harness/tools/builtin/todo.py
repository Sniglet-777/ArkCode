from __future__ import annotations

from typing import Any

from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult


class TodoUpdateTool:
    effect = ToolEffect.WRITE
    name = "todo_update"
    description = "Replace current session todo items."
    input_schema = {
        "type": "object",
        "properties": {"items": {"type": "array"}},
        "required": ["items"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        raw_items = tool_input.get("items", [])
        if not isinstance(raw_items, list):
            return ToolResult(False, "items must be a list")
        items: list[dict[str, str]] = []
        in_progress = 0
        for raw in raw_items:
            if not isinstance(raw, dict):
                return ToolResult(False, "todo item must be an object")
            content = str(raw.get("content", "")).strip()
            status = str(raw.get("status", "pending"))
            if not content:
                return ToolResult(False, "todo content is required")
            if status not in {"pending", "in_progress", "completed"}:
                return ToolResult(False, f"invalid todo status: {status}")
            if status == "in_progress":
                in_progress += 1
            items.append({"content": content, "status": status})
        if in_progress > 1:
            return ToolResult(False, "only one todo may be in_progress")
        ctx.todos[:] = items
        if ctx.todo_store is not None:
            ctx.todo_store.replace(ctx.session_id, ctx.agent_id, items)
        return ToolResult(True, f"Updated {len(items)} todos", {"count": len(items)})
