"""CLI 入口：组装所有组件并运行 REPL。

对应 s20_comprehensive/code.py 的 __main__ 块。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, cast

# Windows 终端 UTF-8 支持
if sys.platform == "win32":
    cast(Any, sys.stdout).reconfigure(encoding="utf-8", errors="replace")
    cast(Any, sys.stderr).reconfigure(encoding="utf-8", errors="replace")

from code_agent_harness.background.manager import BackgroundJobManager
from code_agent_harness.config import HarnessConfig, load_config
from code_agent_harness.context.manager import ContextManager
from code_agent_harness.environment.base import Environment
from code_agent_harness.environment.docker import DockerEnvironment
from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.hooks.payloads import HookResult, HookType
from code_agent_harness.llm.base import LLMClient
from code_agent_harness.mcp.adapter import MCPAdapter
from code_agent_harness.mcp.registry import MCPRegistry
from code_agent_harness.permissions.approval import InteractiveApprovalBroker
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.persistence.transcript import TranscriptStore
from code_agent_harness.persistence.worktree_store import WorktreeStore
from code_agent_harness.runtime.bounded import BoundedExecutionManager
from code_agent_harness.runtime.errors import RecoveryConfig
from code_agent_harness.runtime.execution_scope import ExecutionScope
from code_agent_harness.runtime.loop import AgentLoop
from code_agent_harness.runtime.services import HarnessServices
from code_agent_harness.runtime.session import AgentSession
from code_agent_harness.tasks.store import TaskStore
from code_agent_harness.tasks.todo_store import TodoStore
from code_agent_harness.tools.base import ToolContext
from code_agent_harness.tools.builtin import register_builtin_tools
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def _create_llm_client(config: HarnessConfig) -> LLMClient:
    """根据配置创建 LLM 客户端。"""
    provider = config.llm.provider.lower()
    if provider == "anthropic":
        from code_agent_harness.llm.anthropic_client import AnthropicClient
        return AnthropicClient(
            base_url=config.llm.base_url or None,
            default_model=config.llm.model,
        )
    elif provider == "openai":
        from code_agent_harness.llm.openai_client import OpenAIClient

        return OpenAIClient(base_url=config.llm.base_url or None)
    elif provider == "fake":
        from code_agent_harness.llm.fake_client import FakeLLMClient
        return FakeLLMClient()
    else:
        raise ValueError(f"Unknown LLM provider: {provider}. Use 'anthropic', 'openai', or 'fake'.")


def _register_default_hooks(hooks: HookManager) -> None:
    """Register default lifecycle hooks for logging and basic validation."""

    def log_user_prompt(payload: dict[str, object]) -> HookResult:
        text = str(payload.get("input", ""))
        if len(text) > 200:
            text = text[:200] + "..."
        print(f"[Hook] UserPromptSubmit: {text}")
        return HookResult(allow=True)

    def log_pre_tool(payload: dict[str, object]) -> HookResult:
        tool = payload.get("tool", "unknown")
        print(f"[Hook] PreToolUse: {tool}")
        return HookResult(allow=True)

    def log_post_tool(payload: dict[str, object]) -> HookResult:
        tool = payload.get("tool", "unknown")
        result = str(payload.get("result", ""))
        if len(result) > 100:
            result = result[:100] + "..."
        print(f"[Hook] PostToolUse: {tool} -> {result}")
        return HookResult(allow=True)

    def log_stop(payload: dict[str, object]) -> HookResult:
        text = str(payload.get("text", ""))
        if len(text) > 100:
            text = text[:100] + "..."
        print(f"[Hook] Stop: {text}")
        return HookResult(allow=True)

    hooks.register(HookType.USER_PROMPT_SUBMIT, "*", log_user_prompt)
    hooks.register(HookType.PRE_TOOL_USE, "*", log_pre_tool)
    hooks.register(HookType.POST_TOOL_USE, "*", log_post_tool)
    hooks.register(HookType.STOP, "*", log_stop)


def _create_environment(config: HarnessConfig) -> Environment:
    if config.sandbox.mode == "docker":
        return DockerEnvironment(
            config.workspace.root,
            config.sandbox,
            max_output_chars=config.runtime.max_tool_output_chars,
        )
    return LocalEnvironment(config.workspace.root, config.runtime.max_tool_output_chars)


def build_services(root: Path | None = None) -> HarnessServices:
    config = load_config(root)
    llm = _create_llm_client(config)
    environment = _create_environment(config)
    session = AgentSession()
    transcript = TranscriptStore(config.workspace.root, session.id)
    transcript.append("sandbox_metadata", config.sandbox.metadata())
    task_store = TaskStore(config.workspace.root)
    todo_store = TodoStore(config.workspace.root)
    worktree_store = WorktreeStore(config.workspace.root)
    background = BackgroundJobManager(config.workspace.root, environment)
    mcp_registry = MCPRegistry()
    tool_context = ToolContext(
        environment,
        task_store,
        background,
        mcp_registry,
        todo_store=todo_store,
        session_id=session.id,
    )
    registry = ToolRegistry()
    registry.register_many(register_builtin_tools())
    hooks = HookManager()
    _register_default_hooks(hooks)
    policy = PolicyEngine(
        config.workspace.root,
        default_shell=config.permissions.default_shell,
        default_write=config.permissions.default_write,
        network=config.permissions.network,
    )
    executions = BoundedExecutionManager()
    dispatcher = ToolDispatcher(
        registry,
        tool_context,
        policy,
        hooks,
        transcript,
        approval_broker=InteractiveApprovalBroker(),
        execution_manager=executions,
    )
    context = ContextManager(
        config.workspace.root,
        config.llm.model,
        llm=llm,
        task_store=task_store,
        background=background,
        repo_map_chars=config.context.repo_map_chars,
        context_limit=config.context.context_limit,
        keep_recent_tool_results=config.context.keep_recent_tool_results,
        persist_threshold=config.context.persist_threshold,
        max_tool_result_budget=config.context.max_tool_result_budget,
        todo_store=todo_store,
        session_id=session.id,
    )
    scope = ExecutionScope(
        session_id=session.id,
        agent_id="main",
        workspace=config.workspace.root,
        capabilities=frozenset({"read", "write", "process", "network", "external"}),
        max_turns=config.runtime.max_turns,
        max_tool_calls=config.runtime.max_turns * 8,
    )
    return HarnessServices(
        config=config,
        llm=llm,
        environment=environment,
        session=session,
        scope=scope,
        transcript=transcript,
        tasks=task_store,
        todos=todo_store,
        worktree_store=worktree_store,
        background=background,
        mcp_registry=mcp_registry,
        tool_registry=registry,
        hooks=hooks,
        policy=policy,
        dispatcher=dispatcher,
        context=context,
        executions=executions,
    )


def build_loop(
    root: Path | None = None, services: HarnessServices | None = None
) -> AgentLoop:
    services = services or build_services(root)
    config = services.config
    recovery_config = RecoveryConfig(
        max_retries=config.runtime.max_retries,
        max_consecutive_529=config.runtime.max_consecutive_529,
        base_delay_ms=config.runtime.base_delay_ms,
        escalated_max_tokens=config.runtime.escalated_max_tokens,
        fallback_model=config.llm.fallback_model,
    )
    loop = AgentLoop(
        services.llm,
        services.context,
        services.dispatcher,
        services.tool_registry,
        services.hooks,
        services.transcript,
        session=services.session,
        max_turns=config.runtime.max_turns,
        recovery_config=recovery_config,
        default_max_tokens=config.runtime.default_max_tokens,
        scope=services.scope,
        execution_manager=services.executions,
    )
    services.hooks.run(
        HookType.SESSION_START, "*", {"session_id": services.session.id}
    )
    return loop


def render_command(loop: AgentLoop, user_input: str) -> str | None:
    parts = user_input.split()
    command = parts[0]
    args = parts[1:]

    if command == "/help":
        return "\n".join(
            [
                "/help - show commands",
                "/status - show session and transcript path",
                "/tools - list registered tools",
                "/hooks - list registered hooks",
                "/jobs - list background jobs",
                "/tasks - list persistent tasks",
                "/mcp [connect mock] - show or connect MCP servers",
                "/memory - show memory path and content",
                "/compact - trigger manual context compaction",
                "/exit - end session",
            ]
        )
    if command == "/tools":
        return "\n".join(loop.registry.names())
    if command == "/status":
        return f"session={loop.session.id}\ntranscript={loop.transcript.path}"
    if command in {"/hook", "/hooks"}:
        hooks = loop.hooks.describe()
        return "\n".join(hooks) if hooks else "No hooks registered."
    if command == "/jobs":
        background = loop.dispatcher.context.background
        if background is None:
            return "Background manager is not configured."
        jobs = background.snapshot()
        if not jobs:
            return "No background jobs."
        return "\n".join(
            f"{job['id']} [{job['status']}] {job['command']}"
            for job in jobs
        )
    if command == "/tasks":
        task_store = loop.dispatcher.context.task_store
        if task_store is None:
            return "Task store is not configured."
        tasks = task_store.list()
        if not tasks:
            return "No tasks."
        return "\n".join(f"{task.id} [{task.status}] {task.title}" for task in tasks)
    if command == "/mcp":
        registry = loop.dispatcher.context.mcp_registry
        if registry is None:
            return "MCP registry is not configured."
        if args == ["connect", "mock"]:
            result = loop.dispatcher.dispatch("mcp_connect", {"server": "mock"}, loop.scope)
            if result.ok:
                loop.registry.register_many(MCPAdapter(registry).tools_for_server("mock"))
            return result.content
        servers = registry.status()
        return "\n".join(servers) if servers else "No MCP servers connected."
    if command == "/memory":
        memory = loop.context.memory.read()
        path = loop.context.memory.path
        return f"path={path}\n" + (memory if memory else "(empty)")
    if command == "/compact":
        before = len(loop.session.messages)
        loop.session.messages = loop.context.compact_messages(loop.session.messages)
        after = len(loop.session.messages)
        return f"Compacted: {before} → {after} messages"
    if command.startswith("/"):
        return f"Unknown command: {command}. Type /help."
    return None


def main() -> None:
    # 仅在 CLI 入口加载 .env，不干扰测试
    try:
        from dotenv import load_dotenv
        load_dotenv(override=False)
    except ImportError:
        pass

    loop = build_loop()
    try:
        provider = loop.llm.__class__.__name__
        print(f"Code Agent Harness (LLM: {provider}). Type /help for commands, /exit to quit.")
        while True:
            try:
                user_input = input("> ").strip()
            except EOFError:
                break
            if not user_input:
                continue
            if user_input == "/exit":
                break
            command_output = render_command(loop, user_input)
            if command_output is not None:
                print(command_output)
                continue
            result = loop.run_turn(user_input)
            print(result.text)
        print(f"Transcript: {loop.transcript.path}")
    finally:
        loop.hooks.run(HookType.SESSION_END, "*", {"session_id": loop.session.id})
        background = loop.dispatcher.context.background
        if background is not None:
            background.close()
        loop.execution_manager.close()
        environment = loop.dispatcher.context.environment
        close = getattr(environment, "close", None)
        if callable(close):
            close()


if __name__ == "__main__":
    main()
