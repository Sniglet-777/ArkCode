"""Anthropic Claude API 客户端实现。

将 harness 内部的 Message/ToolSpec 格式转换为 Anthropic Messages API 格式，
并将 API 响应解析回 LLMResponse。

Provider wire dictionaries are created only in this adapter. The runtime keeps
provider-neutral content block dataclasses.
"""

from __future__ import annotations

import os
from typing import Any

from code_agent_harness.llm.base import (
    LLMClient,
    LLMRequest,
    LLMResponse,
    Message,
    TextBlock,
    ToolCall,
    ToolResultBlock,
    ToolSpec,
    ToolUseBlock,
)


def _load_dotenv_if_available() -> None:
    """尝试加载 .env 文件（如果 python-dotenv 已安装）。"""
    try:
        from dotenv import load_dotenv
        load_dotenv(override=False)
    except ImportError:
        pass


def _convert_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    """ToolSpec → Anthropic tool 定义格式。"""
    return [
        {
            "name": t.name,
            "description": t.description,
            "input_schema": t.input_schema,
        }
        for t in tools
    ]


def _blocks_to_anthropic(message: Message) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for block in message.blocks:
        if isinstance(block, TextBlock):
            result.append({"type": "text", "text": block.text})
        elif isinstance(block, ToolUseBlock):
            result.append(
                {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
            )
        elif isinstance(block, ToolResultBlock):
            item: dict[str, Any] = {
                "type": "tool_result",
                "tool_use_id": block.tool_use_id,
                "content": block.content,
            }
            if block.is_error:
                item["is_error"] = True
            result.append(item)
    return result


def _is_tool_result_blocks(blocks: list[dict[str, Any]]) -> bool:
    """Compatibility helper retained at the provider wire boundary."""
    return bool(blocks) and blocks[0].get("type") == "tool_result"


def _messages_to_anthropic(messages: list[Message]) -> list[dict[str, Any]]:
    """将 harness Message 列表转换为 Anthropic messages 格式。

    转换规则：
    - 如果 Message 有 raw_content_blocks 且是 tool_result → {"role":"user","content": blocks}
    - 如果 Message 有 raw_content_blocks 且是 assistant → {"role":"assistant","content": blocks}
    - user 消息 → {"role":"user","content": text}
    - assistant 消息 → {"role":"assistant","content": text}
    - tool 消息（无 raw blocks）→ {"role":"user","content":[{"type":"tool_result",...}]}
    """
    result: list[dict[str, Any]] = []
    for msg in messages:
        if msg.blocks:
            role = "user" if isinstance(msg.blocks[0], ToolResultBlock) else msg.role
            content = msg.raw_content_blocks or _blocks_to_anthropic(msg)
            result.append({"role": role, "content": content})
        elif msg.role == "tool":
            result.append({
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "unknown",
                        "content": msg.content,
                    }
                ],
            })
        else:
            result.append({"role": msg.role, "content": msg.content})
    return result


def _parse_response(response: Any) -> LLMResponse:
    """将 Anthropic API 响应解析为 LLMResponse。"""
    text_parts: list[str] = []
    tool_calls: list[ToolCall] = []
    blocks: list[TextBlock | ToolUseBlock] = []

    for block in response.content:
        if block.type == "text":
            text_parts.append(block.text)
            blocks.append(TextBlock(block.text))
        elif block.type == "tool_use":
            tc = ToolCall(id=block.id, name=block.name, input=block.input)
            tool_calls.append(tc)
            blocks.append(ToolUseBlock(block.id, block.name, block.input))

    return LLMResponse(
        text="\n".join(text_parts),
        tool_calls=tool_calls,
        raw={"id": response.id, "model": response.model, "stop_reason": response.stop_reason},
        stop_reason=response.stop_reason or "",
        blocks=tuple(blocks),
    )


class AnthropicClient(LLMClient):
    """Anthropic Claude API 客户端。

    支持通过环境变量配置：
    - ANTHROPIC_API_KEY: API 密钥（必需）
    - ANTHROPIC_BASE_URL: 自定义 base URL（可选，用于兼容 provider）
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        default_model: str = "claude-sonnet-4-6",
    ) -> None:
        _load_dotenv_if_available()

        try:
            from anthropic import Anthropic
        except ImportError as exc:
            raise RuntimeError(
                "anthropic package is required for AnthropicClient. "
                "Install it with: pip install anthropic"
            ) from exc

        self.default_model = default_model
        resolved_url = (
            base_url if base_url is not None else (os.getenv("ANTHROPIC_BASE_URL") or None)
        )
        # Anthropic SDK 自动从环境变量读取：
        #   ANTHROPIC_API_KEY  → api_key 认证
        #   ANTHROPIC_AUTH_TOKEN → auth_token 认证（兼容 provider 使用）
        # 仅当调用者显式传入 api_key 时才覆盖
        kwargs: dict[str, Any] = {}
        if api_key is not None:
            kwargs["api_key"] = api_key
        if resolved_url is not None:
            kwargs["base_url"] = resolved_url
        self._client = Anthropic(**kwargs)

    def complete(self, request: LLMRequest) -> LLMResponse:
        model = request.model or self.default_model
        anthropic_messages = _messages_to_anthropic(request.messages)
        anthropic_tools = _convert_tools(request.tools)

        kwargs: dict[str, Any] = {
            "model": model,
            "system": request.system,
            "messages": anthropic_messages,
            "max_tokens": request.max_tokens,
        }
        if anthropic_tools:
            kwargs["tools"] = anthropic_tools

        response = self._client.messages.create(**kwargs)
        return _parse_response(response)
