from __future__ import annotations

from code_agent_harness.hooks.payloads import HookResult


class HookExecutor:
    def execute_inline(self, result: HookResult) -> HookResult:
        return result

