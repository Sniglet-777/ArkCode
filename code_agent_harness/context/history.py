from __future__ import annotations

from dataclasses import dataclass

from code_agent_harness.llm.base import Message


@dataclass(frozen=True)
class HistoryProcessor:
    keep_recent_tool_results: int = 4
    max_message_chars: int = 12_000

    def process(self, messages: list[Message]) -> list[Message]:
        processed: list[Message] = []
        tool_result_indices = [i for i, msg in enumerate(messages) if msg.role == "tool"]
        keep = set(tool_result_indices[-self.keep_recent_tool_results :])
        for index, message in enumerate(messages):
            content = message.content
            if len(content) > self.max_message_chars and index not in keep:
                content = content[: self.max_message_chars] + "\n[truncated]"
            processed.append(
                Message(
                    role=message.role,
                    content=content,
                    raw_content_blocks=message.raw_content_blocks,
                )
            )
        return processed
