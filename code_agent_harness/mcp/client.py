from __future__ import annotations

from typing import Any, Protocol


class MCPClient(Protocol):
    def list_tools(self) -> list[dict[str, Any]]: ...

    def call_tool(self, name: str, tool_input: dict[str, Any]) -> str: ...

