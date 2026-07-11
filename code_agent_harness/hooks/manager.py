from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from code_agent_harness.hooks.payloads import HookResult, HookType
from code_agent_harness.persistence.redaction import Redactor

HookHandler = Callable[[dict[str, Any]], HookResult]


@dataclass(frozen=True)
class HookRegistration:
    hook_type: HookType
    matcher: str
    handler: HookHandler


class HookManager:
    """生命周期钩子管理器：注册、匹配和执行钩子处理函数。

    支持 6 种钩子事件（SessionStart/UserPromptSubmit/PreToolUse/PostToolUse/Stop/SessionEnd），
    通过 matcher 字符串匹配特定工具（精确匹配）或所有工具（通配符 "*"）。
    链式执行所有匹配的钩子，任何一个返回 allow=False 即阻断操作。
    """

    def __init__(self) -> None:
        self._hooks: list[HookRegistration] = []
        self._redactor = Redactor()

    def register(self, hook_type: HookType, matcher: str, handler: HookHandler) -> None:
        self._hooks.append(HookRegistration(hook_type, matcher, handler))

    def describe(self) -> list[str]:
        return [f"{hook.hook_type.value}:{hook.matcher}" for hook in self._hooks]

    def run(self, hook_type: HookType, matcher: str, payload: dict[str, Any]) -> list[HookResult]:
        results: list[HookResult] = []
        safe_payload = self._redactor.redact(payload)
        for hook in self._hooks:
            if hook.hook_type != hook_type:
                continue
            if hook.matcher not in {"*", matcher}:
                continue
            try:
                results.append(hook.handler(safe_payload))
            except Exception as exc:
                results.append(HookResult(allow=False, reason=f"Hook failed: {exc}"))
        return results
