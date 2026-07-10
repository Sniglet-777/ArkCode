from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class HookType(StrEnum):
    SESSION_START = "SessionStart"
    USER_PROMPT_SUBMIT = "UserPromptSubmit"
    PRE_TOOL_USE = "PreToolUse"
    POST_TOOL_USE = "PostToolUse"
    STOP = "Stop"
    SESSION_END = "SessionEnd"


@dataclass(frozen=True)
class HookResult:
    allow: bool = True
    reason: str = ""
    additional_context: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
