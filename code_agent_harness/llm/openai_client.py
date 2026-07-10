from __future__ import annotations

import json
from importlib import import_module
from typing import Any

from code_agent_harness.llm.base import (
    LLMClient,
    LLMRequest,
    LLMResponse,
    Message,
    TextBlock,
    ToolCall,
    ToolResultBlock,
    ToolUseBlock,
)
from code_agent_harness.llm.models import blocks_from_legacy


def _messages_to_openai(messages: list[Message]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for message in messages:
        # Compaction mutates the legacy blocks in place; rebuild the canonical view here.
        blocks = (
            blocks_from_legacy(message.raw_content_blocks)
            if message.raw_content_blocks
            else message.blocks
        )
        text = "\n".join(block.text for block in blocks if isinstance(block, TextBlock))
        uses = [block for block in blocks if isinstance(block, ToolUseBlock)]
        tool_results = [block for block in blocks if isinstance(block, ToolResultBlock)]
        if tool_results:
            for block in tool_results:
                result.append(
                    {"role": "tool", "tool_call_id": block.tool_use_id, "content": block.content}
                )
        elif uses:
            result.append(
                {
                    "role": "assistant",
                    "content": text or None,
                    "tool_calls": [
                        {
                            "id": block.id,
                            "type": "function",
                            "function": {
                                "name": block.name,
                                "arguments": json.dumps(block.input),
                            },
                        }
                        for block in uses
                    ],
                }
            )
        else:
            role = "user" if message.role == "tool" else message.role
            result.append({"role": role, "content": text or message.content})
    return result


def _parse_response(response: Any) -> LLMResponse:
    choice = response.choices[0]
    message = choice.message
    text = message.content or ""
    calls: list[ToolCall] = []
    blocks: list[TextBlock | ToolUseBlock] = []
    if text:
        blocks.append(TextBlock(text))
    for call in message.tool_calls or []:
        raw_arguments = json.loads(call.function.arguments or "{}")
        arguments = raw_arguments if isinstance(raw_arguments, dict) else {}
        calls.append(ToolCall(call.id, call.function.name, arguments))
        blocks.append(ToolUseBlock(call.id, call.function.name, arguments))
    return LLMResponse(
        text=text,
        tool_calls=calls,
        stop_reason=choice.finish_reason or "",
        blocks=tuple(blocks),
    )


class OpenAIClient(LLMClient):
    def __init__(self, api_key: str | None = None, base_url: str | None = None) -> None:
        try:
            openai_module = import_module("openai")
        except ImportError as exc:
            raise RuntimeError("Install the 'openai' package to use OpenAIClient.") from exc
        kwargs: dict[str, Any] = {}
        if api_key is not None:
            kwargs["api_key"] = api_key
        if base_url is not None:
            kwargs["base_url"] = base_url
        self._client = openai_module.OpenAI(**kwargs)

    def complete(self, request: LLMRequest) -> LLMResponse:
        messages = [{"role": "system", "content": request.system}]
        messages.extend(_messages_to_openai(request.messages))
        tools = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                },
            }
            for tool in request.tools
        ]
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            "max_tokens": request.max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
        return _parse_response(self._client.chat.completions.create(**kwargs))
