from __future__ import annotations

from typing import Any

from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult


class TaskCreateTool:
    effect = ToolEffect.WRITE
    name = "task_create"
    description = "Create a persistent task."
    input_schema = {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "description": {"type": "string"},
            "blocked_by": {"type": "array"},
            "effects": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": ["title"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if ctx.task_store is None:
            return ToolResult(False, "Task store is not configured.")
        task = ctx.task_store.create(
            str(tool_input["title"]),
            str(tool_input.get("description", "")),
            [str(item) for item in tool_input.get("blocked_by", [])],
            frozenset(str(item) for item in tool_input.get("effects", [])),
        )
        return ToolResult(True, task.id, {"task_id": task.id})


class TaskListTool:
    effect = ToolEffect.READ
    name = "task_list"
    description = "List persistent tasks."
    input_schema = {"type": "object", "properties": {}}

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if ctx.task_store is None:
            return ToolResult(False, "Task store is not configured.")
        tasks = ctx.task_store.list()
        lines = [f"{task.id} [{task.status}] {task.title}" for task in tasks]
        return ToolResult(True, "\n".join(lines) if lines else "(no tasks)", {"count": len(tasks)})


class TaskUpdateTool:
    effect = ToolEffect.WRITE
    name = "task_update"
    description = "Update agent-editable task metadata. Runtime lifecycle fields are protected."
    input_schema = {
        "type": "object",
        "properties": {
            "task_id": {"type": "string"},
            "title": {"type": "string"},
            "description": {"type": "string"},
            "effects": {"type": "array", "items": {"type": "string"}},
            "status": {"type": "string"},
        },
        "required": ["task_id"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if ctx.task_store is None:
            return ToolResult(False, "Task store is not configured.")
        task_id = str(tool_input["task_id"])
        if "status" in tool_input:
            return ToolResult(
                False,
                "Task lifecycle status is runtime-owned and cannot be updated by task_update.",
                {"task_id": task_id, "error_code": "lifecycle_field_protected"},
            )
        if not any(key in tool_input for key in ("title", "description", "effects")):
            return ToolResult(False, "No editable task metadata was provided.")
        try:
            task = ctx.task_store.update_metadata(
                task_id,
                title=str(tool_input["title"]) if "title" in tool_input else None,
                description=(
                    str(tool_input["description"]) if "description" in tool_input else None
                ),
                effects=(
                    frozenset(str(item) for item in tool_input["effects"])
                    if "effects" in tool_input
                    else None
                ),
            )
        except ValueError as exc:
            return ToolResult(False, str(exc), {"task_id": task_id})
        return ToolResult(True, f"{task.id} metadata updated", {"task_id": task.id})
