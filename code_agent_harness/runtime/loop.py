"""Agent 主循环：驱动 LLM 与工具之间的多轮交互。

集成三大 P0 系统：
1. AnthropicClient — 真实 LLM 调用
2. RecoveryState — 错误恢复（429/529 重试、fallback model、max_tokens 升级）
3. CompactionPipeline — 上下文压缩（tool_result_budget、micro、snip、LLM 摘要）

对应 s20_comprehensive/code.py 中的 agent_loop() 函数。
"""

from __future__ import annotations

from dataclasses import replace

from code_agent_harness.context.manager import ContextManager
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.hooks.payloads import HookType
from code_agent_harness.llm.base import (
    LLMClient,
    LLMRequest,
    LLMResponse,
    Message,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
)
from code_agent_harness.persistence.transcript import TranscriptStore
from code_agent_harness.runtime.bounded import BoundedExecutionManager, run_bounded
from code_agent_harness.runtime.cancellation import CancellationError
from code_agent_harness.runtime.errors import (
    RecoveryConfig,
    RecoveryState,
    RuntimeLimitError,
    is_prompt_too_long_error,
    with_retry,
)
from code_agent_harness.runtime.execution_scope import ExecutionScope, ScopeInactiveError
from code_agent_harness.runtime.models import AgentTurnResult, StopReason
from code_agent_harness.runtime.session import AgentSession
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry

# s20 常量
CONTINUATION_PROMPT = "Continue from the previous response. Do not repeat completed work."
MAX_RECOVERY_RETRIES = 2


class AgentLoop:
    """Agent 主循环。

    核心流程（每轮）：
    1. 压缩上下文（CompactionPipeline.compact）
    2. 构建 LLM 请求（ContextManager.build_request）
    3. 调用 LLM（带 with_retry 重试）
    4. 处理 stop_reason：
       - "end_turn" → 返回文本
       - "tool_use" → 执行工具，追加 tool_result，继续循环
       - "max_tokens" → 升级 max_tokens 或追加 continuation prompt
    5. 如果 prompt-too-long → reactive_compact 后重试
    """

    def __init__(
        self,
        llm: LLMClient,
        context: ContextManager,
        dispatcher: ToolDispatcher,
        registry: ToolRegistry,
        hooks: HookManager,
        transcript: TranscriptStore,
        session: AgentSession | None = None,
        max_turns: int = 30,
        recovery_config: RecoveryConfig | None = None,
        default_max_tokens: int = 8_000,
        scope: ExecutionScope | None = None,
        execution_manager: BoundedExecutionManager | None = None,
    ) -> None:
        self.llm = llm
        self.context = context
        self.dispatcher = dispatcher
        self.registry = registry
        self.hooks = hooks
        self.transcript = transcript
        self.session = session or AgentSession(transcript.session_id)
        self.max_turns = max_turns
        self.recovery_config = recovery_config or RecoveryConfig()
        self.default_max_tokens = default_max_tokens
        self.scope = scope or ExecutionScope(
            session_id=self.session.id,
            agent_id="main",
            workspace=self.context.root,
            capabilities=frozenset({"read", "write", "process", "external"}),
            max_turns=max_turns,
            max_tool_calls=max_turns * 8,
        )
        dispatcher_manager = getattr(dispatcher, "execution_manager", None)
        self.execution_manager = execution_manager or (
            dispatcher_manager
            if isinstance(dispatcher_manager, BoundedExecutionManager)
            else BoundedExecutionManager()
        )

    def run_turn(self, user_input: str) -> AgentTurnResult:
        extra_context: list[str] = []
        for hook_result in self.hooks.run(HookType.USER_PROMPT_SUBMIT, "*", {"input": user_input}):
            if not hook_result.allow:
                return AgentTurnResult(hook_result.reason or "Blocked by hook.", 0, True)
            if hook_result.additional_context:
                extra_context.append(hook_result.additional_context)
        content = user_input
        if extra_context:
            content = user_input + "\n\n" + "\n".join(extra_context)
        self.session.messages.append(Message(role="user", content=content))
        self.transcript.append("user_input", {"content": user_input})
        return self.continue_until_stop()

    def continue_until_stop(self) -> AgentTurnResult:
        state = RecoveryState(config=self.recovery_config)
        max_tokens = self.default_max_tokens
        final_text = ""
        tools_executed_this_turn = False
        effective_max_turns = min(self.max_turns, self.scope.max_turns)
        turns_this_call = 0
        while self.scope.turns_used < effective_max_turns:
            turn = turns_this_call + 1
            try:
                self.scope.consume_turn(self.max_turns)
            except RuntimeError as exc:
                reason = (
                    StopReason.CANCELLED
                    if self.scope.cancellation.cancelled
                    else StopReason.DEADLINE
                )
                return AgentTurnResult(str(exc), turn - 1, True, reason)
            turns_this_call += 1
            # ── 1. 压缩上下文 ──
            self.session.messages = self.context.compact_messages(self.session.messages)

            # ── 2. 构建请求 ──
            request = self.context.build_request(
                self.session.messages, self.registry.list_specs()
            )
            # 覆盖 max_tokens
            request = type(request)(
                model=request.model,
                system=request.system,
                messages=request.messages,
                tools=request.tools,
                max_tokens=max_tokens,
            )
            if not state.current_model:
                state.current_model = request.model

            # ── 3. 调用 LLM（带重试） ──
            def _on_retry(attempt: int, delay: float, err_type: str) -> None:
                print(f"  \033[33m[retry] {err_type} attempt {attempt + 1}, "
                      f"waiting {delay:.1f}s\033[0m")
                self.transcript.append(
                    "retry", {"attempt": attempt, "delay": delay, "error_type": err_type}
                )

            def complete_current_request(current_request: LLMRequest = request) -> LLMResponse:
                return run_bounded(
                    lambda: self.llm.complete(
                        replace(current_request, model=state.current_model)
                    ),
                    self.scope,
                    manager=self.execution_manager,
                    kind="llm.complete",
                    effect="network",
                )

            try:
                response = with_retry(
                    complete_current_request,
                    state,
                    on_retry=_on_retry,
                )
            except RuntimeLimitError:
                # 重试耗尽
                retry_count = state.config.max_retries
                if tools_executed_this_turn:
                    error_msg = (
                        f"LLM call failed after {retry_count} retries (rate limited). "
                        f"Tool calls in this turn DID execute successfully — "
                        f"check /tasks or the workspace for results."
                    )
                else:
                    error_msg = (
                        f"Max retries ({retry_count}) exceeded — API rate limited or "
                        f"overloaded."
                    )
                self.session.messages.append(
                    Message(role="assistant", content=f"[Error] {error_msg}")
                )
                return AgentTurnResult(error_msg, turn, False)
            except Exception as exc:
                if isinstance(exc, (CancellationError, ScopeInactiveError)):
                    reason = (
                        StopReason.DEADLINE
                        if isinstance(exc, ScopeInactiveError)
                        else StopReason.CANCELLED
                    )
                    return AgentTurnResult(str(exc), turn, True, reason)
                try:
                    self.scope.check_active()
                except RuntimeError as scope_exc:
                    reason = (
                        StopReason.CANCELLED
                        if self.scope.cancellation.cancelled
                        else StopReason.DEADLINE
                    )
                    return AgentTurnResult(str(scope_exc), turn, True, reason)
                if is_prompt_too_long_error(exc) and not state.has_attempted_reactive_compact:
                    # prompt-too-long → reactive compact 后重试
                    state.has_attempted_reactive_compact = True
                    self.session.messages = self.context.reactive_compact(self.session.messages)
                    self.transcript.append("reactive_compact", {"trigger": str(exc)})
                    continue
                # 其他不可恢复错误
                error_msg = f"[Error] {type(exc).__name__}: {exc}"
                self.session.messages.append(Message(role="assistant", content=error_msg))
                return AgentTurnResult(error_msg, turn, False)

            # ── 4. 记录响应 ──
            self.transcript.append(
                "assistant_response",
                {
                    "text": response.text,
                    "tool_calls": [call.name for call in response.tool_calls],
                    "stop_reason": response.stop_reason,
                },
            )

            # ── 5. 处理 stop_reason ──

            # max_tokens: 升级或 continuation
            if response.stop_reason == "max_tokens":
                assistant_msg = Message(
                    role="assistant",
                    content=response.text,
                    blocks=response.blocks
                    or ((TextBlock(response.text),) if response.text else ()),
                )
                self.session.messages.append(assistant_msg)

                if not state.has_escalated:
                    # 第一次：升级 max_tokens 并重试
                    max_tokens = state.escalate_max_tokens()
                    self.transcript.append(
                        "max_tokens_escalate", {"new_max_tokens": max_tokens}
                    )
                    continue

                # 已升级过：追加 continuation prompt
                if state.record_recovery():
                    self.session.messages.append(
                        Message(role="user", content=CONTINUATION_PROMPT)
                    )
                    self.transcript.append("continuation", {"count": state.recovery_count})
                    continue

                # recovery 次数耗尽
                return AgentTurnResult(
                    response.text or "Max tokens reached, recovery exhausted.",
                    turn, False,
                )

            # 正常响应（有或没有 tool_calls）
            state.reset_after_success()
            max_tokens = self.default_max_tokens

            assistant_msg = Message(
                role="assistant",
                content=response.text,
                blocks=response.blocks
                or (
                    tuple([TextBlock(response.text)] if response.text else [])
                    + tuple(
                        ToolUseBlock(call.id, call.name, call.input)
                        for call in response.tool_calls
                    )
                ),
            )
            self.session.messages.append(assistant_msg)
            final_text = response.text

            # 没有 tool_calls → 完成
            if not response.tool_calls:
                for hook_result in self.hooks.run(HookType.STOP, "*", {"text": final_text}):
                    if not hook_result.allow:
                        final_text = hook_result.reason or "Stop blocked by hook."
                return AgentTurnResult(final_text, turn, True)

            # 有 tool_calls → 执行工具
            tools_executed_this_turn = True
            for call in response.tool_calls:
                try:
                    self.scope.consume_tool_call()
                except RuntimeError:
                    return AgentTurnResult(
                        "Tool-call budget exhausted.", turn, True, StopReason.TOOL_BUDGET
                    )
                try:
                    self.scope.check_active()
                except RuntimeError as exc:
                    reason = (
                        StopReason.CANCELLED
                        if self.scope.cancellation.cancelled
                        else StopReason.DEADLINE
                    )
                    return AgentTurnResult(str(exc), turn, True, reason)
                self.transcript.append(
                    "tool_call",
                    {"id": call.id, "tool": call.name, "input": call.input},
                )
                tool_result = self.dispatcher.dispatch(call.name, call.input, self.scope)
                self.session.messages.append(
                    Message(
                        role="tool",
                        content=f"{call.name}: {tool_result.content}",
                        blocks=(
                            ToolResultBlock(call.id, tool_result.content, not tool_result.ok),
                        ),
                    )
                )

        return AgentTurnResult(
            final_text or "Max turns reached.",
            turns_this_call,
            False,
            StopReason.TURN_BUDGET,
        )
