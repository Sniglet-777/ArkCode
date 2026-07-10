from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

from code_agent_harness.llm.base import ToolSpec
from code_agent_harness.tools.base import Tool, ToolEffect

_EFFECTS = {
    "read_file": ToolEffect.READ,
    "list_files": ToolEffect.READ,
    "search_text": ToolEffect.READ,
    "write_file": ToolEffect.WRITE,
    "edit_file": ToolEffect.WRITE,
    "run_shell": ToolEffect.PROCESS,
    "background_run": ToolEffect.PROCESS,
    "mcp_connect": ToolEffect.EXTERNAL,
}


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if not hasattr(tool, "effect"):
            cast(Any, tool).effect = _EFFECTS.get(tool.name, ToolEffect.WRITE)
        self._tools[tool.name] = tool

    def register_many(self, tools: Sequence[Tool]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def list_specs(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                tool.name,
                tool.description,
                tool.input_schema,
                str(getattr(tool, "effect", ToolEffect.WRITE)),
            )
            for tool in sorted(self._tools.values(), key=lambda item: item.name)
        ]

    def names(self) -> list[str]:
        return sorted(self._tools)

    def replace_namespace(self, prefix: str, tools: Sequence[Tool]) -> None:
        replacement = dict(self._tools)
        for name in list(replacement):
            if name.startswith(prefix):
                del replacement[name]
        for tool in tools:
            if not tool.name.startswith(prefix):
                raise ValueError("Dynamic tool is outside its namespace.")
            replacement[tool.name] = tool
        self._tools = replacement
