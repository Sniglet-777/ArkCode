from __future__ import annotations

from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.hooks.payloads import HookType
from code_agent_harness.permissions.approval import (
    ApprovalBroker,
    ApprovalRequest,
    DenyApprovalBroker,
    response_allows,
)
from code_agent_harness.permissions.decisions import Decision
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.persistence.transcript import TranscriptStore
from code_agent_harness.runtime.bounded import (
    BoundedExecutionManager,
    HardExecutionUnavailable,
    run_bounded,
)
from code_agent_harness.runtime.cancellation import CancellationError
from code_agent_harness.runtime.execution_scope import ExecutionScope, ScopeInactiveError
from code_agent_harness.tools.base import ToolContext, ToolResult
from code_agent_harness.tools.registry import ToolRegistry
from code_agent_harness.tools.validation import validate_input


class ToolDispatcher:
    """工具调度器：协调钩子、权限策略、工具执行和日志记录。

    执行流程：PreToolUse 钩子 → 权限策略检查 → 工具执行 → PostToolUse 钩子 → transcript 记录。
    任何环节返回 allow=False 或 DENY 都会阻断后续执行。
    """

    def __init__(
        self,
        registry: ToolRegistry,
        context: ToolContext,
        policy: PolicyEngine,
        hooks: HookManager,
        transcript: TranscriptStore | None = None,
        approval_broker: ApprovalBroker | None = None,
        execution_manager: BoundedExecutionManager | None = None,
    ) -> None:
        self.registry = registry
        self.context = context
        self.policy = policy
        self.hooks = hooks
        self.transcript = transcript
        self.approval_broker = approval_broker or DenyApprovalBroker()
        self.execution_manager = execution_manager or BoundedExecutionManager()

    def dispatch(
        self, name: str, tool_input: dict[str, object], scope: ExecutionScope
    ) -> ToolResult:
        tool = self.registry.get(name)
        if tool is None:
            return ToolResult(False, f"Unknown tool: {name}", {"tool": name})
        scope.check_active()
        effect = getattr(tool, "effect", None)
        if effect is None:
            return ToolResult(
                False, "Tool has no declared effect.", {"error_code": "missing_effect"}
            )
        effect_name = str(effect)
        if effect_name not in scope.capabilities:
            return ToolResult(
                False, f"Scope does not allow tool effect: {effect_name}.",
                {"error_code": "scope_capability_denied", "effect": effect_name},
            )
        validation_errors = validate_input(tool.input_schema, tool_input)
        if validation_errors:
            return ToolResult(
                False,
                "; ".join(validation_errors),
                {"tool": name, "error_code": "invalid_input"},
            )

        pre_payload = {"tool": name, "input": tool_input}
        for hook_result in self.hooks.run(HookType.PRE_TOOL_USE, name, pre_payload):
            if not hook_result.allow:
                return ToolResult(
                    False,
                    hook_result.reason or "Blocked by hook.",
                    {"hook": "PreToolUse"},
                )

        decision = self.policy.check_tool(name, tool_input)
        if self.transcript is not None:
            self.transcript.append(
                "permission_decision",
                {
                    "tool": name,
                    "decision": decision.decision.value,
                    "reason": decision.reason,
                },
            )
        if decision.decision == Decision.DENY:
            return ToolResult(False, decision.reason, {"risk": decision.risk})
        if decision.decision == Decision.ASK:
            request = ApprovalRequest.create(
                name, tool_input, decision.reason, decision.risk
            )
            response = self.approval_broker.request(request)
            if not response_allows(request, response):
                return ToolResult(
                    False,
                    f"Approval required: {decision.reason}",
                    {"risk": decision.risk},
                )

        try:
            tool_result = run_bounded(
                lambda: tool.run(tool_input, self.context),
                scope,
                manager=self.execution_manager,
                kind=f"tool:{name}",
                effect=effect_name,
                require_hard=bool(getattr(tool, "requires_hard_deadline", False)),
            )
        except HardExecutionUnavailable as exc:
            return ToolResult(
                False,
                str(exc),
                {
                    "tool": name,
                    "effect": effect_name,
                    "error_code": "hard_execution_adapter_unavailable",
                },
            )
        except (CancellationError, ScopeInactiveError):
            raise
        except Exception as exc:
            scope.check_active()
            tool_result = ToolResult(False, f"Tool failed: {exc}", {"tool": name})

        self.hooks.run(
            HookType.POST_TOOL_USE,
            name,
            {"tool": name, "input": tool_input, "result": tool_result.content},
        )
        if self.transcript is not None:
            self.transcript.append(
                "tool_result",
                {
                    "tool": name,
                    "ok": tool_result.ok,
                    "content": tool_result.content,
                    "metadata": tool_result.metadata,
                },
            )
        return tool_result
