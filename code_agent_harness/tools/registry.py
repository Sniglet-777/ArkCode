from __future__ import annotations

from collections.abc import Sequence

from code_agent_harness.llm.base import ToolSpec
from code_agent_harness.tools.base import Tool


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def register_many(self, tools: Sequence[Tool]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def list_specs(self) -> list[ToolSpec]:
        return [
            ToolSpec(tool.name, tool.description, tool.input_schema)
            for tool in sorted(self._tools.values(), key=lambda item: item.name)
        ]

    def names(self) -> list[str]:
        return sorted(self._tools)
