from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from code_agent_harness.background.manager import BackgroundJobManager
    from code_agent_harness.environment.base import Environment
    from code_agent_harness.mcp.registry import MCPRegistry
    from code_agent_harness.tasks.store import TaskStore
    from code_agent_harness.tasks.todo_store import TodoStore


class ToolEffect(StrEnum):
    READ = "read"
    WRITE = "write"
    PROCESS = "process"
    NETWORK = "network"
    EXTERNAL = "external"


@dataclass
class ToolResult:
    ok: bool
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    display: str | None = None


@dataclass
class ToolContext:
    environment: Environment
    task_store: TaskStore | None = None
    background: BackgroundJobManager | None = None
    mcp_registry: MCPRegistry | None = None
    todos: list[dict[str, str]] = field(default_factory=list)
    todo_store: TodoStore | None = None
    session_id: str = "session"
    agent_id: str = "main"


class Tool(Protocol):
    name: str
    description: str
    input_schema: dict[str, Any]
    effect: ToolEffect

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult: ...
