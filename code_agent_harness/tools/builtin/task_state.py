from __future__ import annotations

from typing import Any

from code_agent_harness.tasks.graph import TaskGraph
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
    description = "Update task status."
    input_schema = {
        "type": "object",
        "properties": {"task_id": {"type": "string"}, "status": {"type": "string"}},
        "required": ["task_id", "status"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if ctx.task_store is None:
            return ToolResult(False, "Task store is not configured.")
        task_id = str(tool_input["task_id"])
        status = str(tool_input["status"])
        if status not in {
            "pending", "in_progress", "cancelling", "stuck", "blocked",
            "completed", "failed", "cancelled", "timed_out",
        }:
            return ToolResult(False, f"invalid task status: {status}")
        if status == "in_progress" and not TaskGraph(ctx.task_store).can_start(task_id):
            return ToolResult(False, f"Task {task_id} is blocked by unfinished dependencies.")
        task = ctx.task_store.update_status(task_id, status)  # type: ignore[arg-type]
        return ToolResult(True, f"{task.id} -> {task.status}", {"task_id": task.id})
