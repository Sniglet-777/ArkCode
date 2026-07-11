from __future__ import annotations

from dataclasses import dataclass

from code_agent_harness.background.manager import BackgroundJobManager
from code_agent_harness.config import HarnessConfig
from code_agent_harness.context.manager import ContextManager
from code_agent_harness.environment.base import Environment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.llm.base import LLMClient
from code_agent_harness.mcp.registry import MCPRegistry
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.persistence.transcript import TranscriptStore
from code_agent_harness.persistence.worktree_store import WorktreeStore
from code_agent_harness.runtime.bounded import BoundedExecutionManager
from code_agent_harness.runtime.execution_scope import ExecutionScope
from code_agent_harness.runtime.session import AgentSession
from code_agent_harness.tasks.store import TaskStore
from code_agent_harness.tasks.todo_store import TodoStore
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


@dataclass
class HarnessServices:
    config: HarnessConfig
    llm: LLMClient
    environment: Environment
    session: AgentSession
    scope: ExecutionScope
    transcript: TranscriptStore
    tasks: TaskStore
    todos: TodoStore
    worktree_store: WorktreeStore
    background: BackgroundJobManager
    mcp_registry: MCPRegistry
    tool_registry: ToolRegistry
    hooks: HookManager
    policy: PolicyEngine
    dispatcher: ToolDispatcher
    context: ContextManager
    executions: BoundedExecutionManager
