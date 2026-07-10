from __future__ import annotations

import json
import shlex
import subprocess
from typing import Any

from code_agent_harness.hooks.payloads import HookResult
from code_agent_harness.persistence.redaction import Redactor


class SubprocessHookExecutor:
    def execute(self, command: str, payload: dict[str, Any], timeout: int = 5) -> HookResult:
        safe_payload = Redactor().redact(payload)
        try:
            result = subprocess.run(
                shlex.split(command),
                input=json.dumps(safe_payload),
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return HookResult(allow=False, reason=f"Hook execution failed: {exc}")
        if result.returncode != 0:
            return HookResult(allow=False, reason=result.stderr.strip() or "Hook rejected.")
        if not result.stdout.strip():
            return HookResult()
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError:
            return HookResult(allow=False, reason="Hook returned invalid JSON.")
        return HookResult(
            allow=data.get("decision", "allow") == "allow",
            reason=str(data.get("reason", "")),
            additional_context=str(data.get("additional_context", "")),
        )
