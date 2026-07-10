from __future__ import annotations

from code_agent_harness.tools.base import Tool
from code_agent_harness.tools.builtin.background import BackgroundCheckTool, BackgroundRunTool
from code_agent_harness.tools.builtin.edit import EditFileTool
from code_agent_harness.tools.builtin.filesystem import ListFilesTool, ReadFileTool, WriteFileTool
from code_agent_harness.tools.builtin.mcp import MCPConnectTool, MCPStatusTool
from code_agent_harness.tools.builtin.search import SearchTextTool
from code_agent_harness.tools.builtin.shell import RunShellTool
from code_agent_harness.tools.builtin.task_state import TaskCreateTool, TaskListTool, TaskUpdateTool
from code_agent_harness.tools.builtin.todo import TodoUpdateTool


def register_builtin_tools() -> list[Tool]:
    return [
        ReadFileTool(),
        WriteFileTool(),
        EditFileTool(),
        ListFilesTool(),
        SearchTextTool(),
        RunShellTool(),
        TodoUpdateTool(),
        TaskCreateTool(),
        TaskListTool(),
        TaskUpdateTool(),
        BackgroundRunTool(),
        BackgroundCheckTool(),
        MCPConnectTool(),
        MCPStatusTool(),
    ]
