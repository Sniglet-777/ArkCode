from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from code_agent_harness.background.manager import BackgroundJobManager
from code_agent_harness.context.compaction import CompactionPipeline
from code_agent_harness.context.history import HistoryProcessor
from code_agent_harness.context.memory import MemoryStore
from code_agent_harness.context.prompt import PromptBuilder
from code_agent_harness.context.repo_map import RepoMapBuilder
from code_agent_harness.llm.base import LLMClient, LLMRequest, Message, ToolSpec
from code_agent_harness.tasks.store import TaskStore
from code_agent_harness.tasks.todo_store import TodoStore


@dataclass
class ContextBundle:
    system: str
    messages: list[Message] = field(default_factory=list)


class ContextManager:
    """上下文管理器：组装发给 LLM 的完整请求。

    将系统提示、记忆、仓库符号地图、任务状态、后台通知等信息注入 system prompt，
    同时通过 CompactionPipeline 对历史消息做多层级压缩，控制总 token 量。
    """

    def __init__(
        self,
        root: Path,
        model: str,
        llm: LLMClient | None = None,
        task_store: TaskStore | None = None,
        background: BackgroundJobManager | None = None,
        repo_map_chars: int = 4_000,
        context_limit: int = 120_000,
        keep_recent_tool_results: int = 4,
        persist_threshold: int = 30_000,
        max_tool_result_budget: int = 200_000,
        todo_store: TodoStore | None = None,
        session_id: str = "session",
        agent_id: str = "main",
    ) -> None:
        self.root = root
        self.model = model
        self.history = HistoryProcessor(keep_recent_tool_results=keep_recent_tool_results)
        self.memory = MemoryStore(root)
        self.repo_map = RepoMapBuilder(root, max_chars=repo_map_chars)
        self.prompt = PromptBuilder()
        self.task_store = task_store
        self.background = background
        self.todo_store = todo_store
        self.session_id = session_id
        self.agent_id = agent_id
        # 当 llm 为 None 时，compaction 的 LLM 摘要功能不可用（仅跳过该层级）
        self.compaction = CompactionPipeline(
            llm=llm,
            root=root,
            context_limit=context_limit,
            keep_recent_tool_results=keep_recent_tool_results,
            persist_threshold=persist_threshold,
            max_tool_result_budget=max_tool_result_budget,
        ) if llm else None

    def build_request(self, messages: list[Message], tools: list[ToolSpec]) -> LLMRequest:
        task_summary = self._task_summary()
        notifications = self._notifications()
        system = self.prompt.build(
            memory=self.memory.read(),
            repo_map=self.repo_map.build(),
            task_summary=task_summary,
            notifications=notifications,
            todos=self._todos(),
        )
        return LLMRequest(
            model=self.model,
            system=system,
            messages=self.history.process(messages),
            tools=tools,
        )

    def compact_messages(self, messages: list[Message]) -> list[Message]:
        """运行压缩管线。在 LLM 调用前调用。"""
        if self.compaction:
            return self.compaction.compact(messages, model=self.model)
        return messages

    def reactive_compact(self, messages: list[Message]) -> list[Message]:
        """prompt-too-long 时的紧急压缩。"""
        if self.compaction:
            return self.compaction.reactive_compact(messages, model=self.model)
        return messages

    def _task_summary(self) -> str:
        if self.task_store is None:
            return ""
        tasks = self.task_store.list()
        return "\n".join(f"{task.id} [{task.status}] {task.title}" for task in tasks)

    def _notifications(self) -> str:
        if self.background is None:
            return ""
        return "\n".join(note.message for note in self.background.drain_notifications())

    def _todos(self) -> str:
        if self.todo_store is None:
            return ""
        return "\n".join(
            f"[{item.status}] {item.content}"
            for item in self.todo_store.list(self.session_id, self.agent_id)
        )
