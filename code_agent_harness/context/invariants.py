from __future__ import annotations

from code_agent_harness.llm.base import Message, ToolResultBlock, ToolUseBlock


def validate_message_invariants(messages: list[Message]) -> None:
    pending: set[str] = set()
    for message in messages:
        for block in message.blocks:
            if isinstance(block, ToolUseBlock):
                pending.add(block.id)
            elif isinstance(block, ToolResultBlock):
                if block.tool_use_id not in pending:
                    raise ValueError(f"orphan tool result: {block.tool_use_id}")
                pending.remove(block.tool_use_id)
