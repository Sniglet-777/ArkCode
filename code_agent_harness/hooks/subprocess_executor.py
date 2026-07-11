from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
from typing import Any

from code_agent_harness.hooks.payloads import HookResult
from code_agent_harness.persistence.redaction import Redactor


class SubprocessHookExecutor:
    def execute(self, command: str, payload: dict[str, Any], timeout: int = 5) -> HookResult:
        safe_payload = Redactor().redact(payload)
        try:
            process = subprocess.Popen(
                shlex.split(command),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
            )
            try:
                stdout, stderr = process.communicate(json.dumps(safe_payload), timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    stdout, stderr = process.communicate(timeout=1)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    stdout, stderr = process.communicate()
                return HookResult(allow=False, reason="Hook execution timed out.")
        except OSError as exc:
            return HookResult(allow=False, reason=f"Hook execution failed: {exc}")
        if process.returncode != 0:
            return HookResult(allow=False, reason=stderr.strip() or "Hook rejected.")
        if not stdout.strip():
            return HookResult()
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            return HookResult(allow=False, reason="Hook returned invalid JSON.")
        return HookResult(
            allow=data.get("decision", "allow") == "allow",
            reason=str(data.get("reason", "")),
            additional_context=str(data.get("additional_context", "")),
        )
