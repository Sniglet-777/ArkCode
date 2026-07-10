from __future__ import annotations

from typing import Any


class MockMCPServer:
    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "echo",
                "description": "Echo input text.",
                "input_schema": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                    "required": ["text"],
                },
            }
        ]

    def call_tool(self, name: str, tool_input: dict[str, Any]) -> str:
        if name != "echo":
            raise ValueError(f"Unknown MCP tool: {name}")
        text = tool_input.get("text", "")
        return str(text)

