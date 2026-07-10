from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, TypeAlias


@dataclass(frozen=True)
class TextBlock:
    text: str


@dataclass(frozen=True)
class ToolUseBlock:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class ToolResultBlock:
    tool_use_id: str
    content: str
    is_error: bool = False


ContentBlock: TypeAlias = TextBlock | ToolUseBlock | ToolResultBlock


def blocks_from_legacy(items: list[dict[str, Any]]) -> tuple[ContentBlock, ...]:
    blocks: list[ContentBlock] = []
    for item in items:
        kind = item.get("type")
        if kind == "text":
            blocks.append(TextBlock(str(item.get("text", ""))))
        elif kind == "tool_use":
            raw_input = item.get("input", {})
            blocks.append(
                ToolUseBlock(
                    id=str(item.get("id", "")),
                    name=str(item.get("name", "")),
                    input=raw_input if isinstance(raw_input, dict) else {},
                )
            )
        elif kind == "tool_result":
            blocks.append(
                ToolResultBlock(
                    tool_use_id=str(item.get("tool_use_id", "")),
                    content=str(item.get("content", "")),
                    is_error=bool(item.get("is_error", False)),
                )
            )
    return tuple(blocks)


def blocks_to_legacy(blocks: tuple[ContentBlock, ...]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for block in blocks:
        if isinstance(block, TextBlock):
            result.append({"type": "text", "text": block.text})
        elif isinstance(block, ToolUseBlock):
            result.append(
                {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
            )
        else:
            item: dict[str, Any] = {
                "type": "tool_result",
                "tool_use_id": block.tool_use_id,
                "content": block.content,
            }
            if block.is_error:
                item["is_error"] = True
            result.append(item)
    return result


@dataclass
class Message:
    role: Literal["user", "assistant", "tool"]
    content: str
    blocks: tuple[ContentBlock, ...] = ()
    # One-release compatibility input for existing transcript/compaction readers.
    raw_content_blocks: list[dict[str, Any]] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if self.raw_content_blocks and not self.blocks:
            self.blocks = blocks_from_legacy(self.raw_content_blocks)
        elif self.blocks and not self.raw_content_blocks:
            self.raw_content_blocks = blocks_to_legacy(self.blocks)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    effect: str = "read"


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
    blocks: tuple[ContentBlock, ...] = ()
    raw_content_blocks: list[dict[str, Any]] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if self.raw_content_blocks and not self.blocks:
            object.__setattr__(self, "blocks", blocks_from_legacy(self.raw_content_blocks))
        elif self.blocks and not self.raw_content_blocks:
            object.__setattr__(self, "raw_content_blocks", blocks_to_legacy(self.blocks))
