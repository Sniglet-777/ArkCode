from __future__ import annotations

from typing import Protocol

from code_agent_harness.llm.models import (
    ContentBlock,
    LLMRequest,
    LLMResponse,
    Message,
    TextBlock,
    ToolCall,
    ToolResultBlock,
    ToolSpec,
    ToolUseBlock,
)

__all__ = [
    "ContentBlock",
    "LLMClient",
    "LLMRequest",
    "LLMResponse",
    "Message",
    "TextBlock",
    "ToolCall",
    "ToolResultBlock",
    "ToolSpec",
    "ToolUseBlock",
]


class LLMClient(Protocol):
    def complete(self, request: LLMRequest) -> LLMResponse: ...
