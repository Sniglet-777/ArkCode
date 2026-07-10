from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Message:
    """Harness 内部消息格式。

    role: "user" | "assistant" | "tool"
    content: 人类可读的文本摘要（始终有值，用于日志 / transcript / 非 LLM 消费者）
    raw_content_blocks: Anthropic API 的原始 content blocks（可选）。
        assistant 消息:
            [{"type":"text","text":...}, {"type":"tool_use","id":...,"name":...}]
        tool 消息:      [{"type":"tool_result","tool_use_id":...,"content":...}]
        当此字段非空时，AnthropicClient 会使用它而非 content 文本进行 API 调用。
    """
    role: str
    content: str
    raw_content_blocks: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class LLMRequest:
    model: str
    system: str
    messages: list[Message]
    tools: list[ToolSpec]
    max_tokens: int = 8_000


@dataclass(frozen=True)
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)
    stop_reason: str = ""
    # 原始 Anthropic content blocks，用于在 session 中保留 tool_use 结构
    raw_content_blocks: list[dict[str, Any]] = field(default_factory=list)


class LLMClient(Protocol):
    def complete(self, request: LLMRequest) -> LLMResponse: ...
