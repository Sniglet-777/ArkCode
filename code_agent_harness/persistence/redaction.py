from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any


class Redactor:
    _patterns = (
        re.compile(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*([^\s,;]+)"),
        re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    )
    _sensitive_keys = {"api_key", "token", "password", "secret", "authorization"}

    def redact_text(self, value: str) -> str:
        redacted = value
        for pattern in self._patterns:
            if pattern.groups >= 2:
                redacted = pattern.sub(lambda match: f"{match.group(1)}=[REDACTED]", redacted)
            else:
                redacted = pattern.sub("[REDACTED]", redacted)
        return redacted

    def redact(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, Mapping):
            return {
                key: "[REDACTED]"
                if str(key).lower() in self._sensitive_keys
                else self.redact(item)
                for key, item in value.items()
            }
        if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
            return [self.redact(item) for item in value]
        return value
