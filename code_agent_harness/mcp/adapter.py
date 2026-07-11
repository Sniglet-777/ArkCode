from __future__ import annotations

from typing import Any

from code_agent_harness.llm.base import ToolSpec
from code_agent_harness.mcp.registry import MCPRegistry
from code_agent_harness.tools.base import Tool, ToolContext, ToolEffect, ToolResult


class MCPTool(Tool):
    effect = ToolEffect.EXTERNAL
    def __init__(self, server: str, tool_name: str, spec: ToolSpec, registry: MCPRegistry) -> None:
        self.server = server
        self.tool_name = tool_name
        self.name = f"mcp__{server}__{tool_name}"
        self.description = spec.description
        self.input_schema = spec.input_schema
        self.registry = registry

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        try:
            content = self.registry.get(self.server).call_tool(self.tool_name, tool_input)
            return ToolResult(ok=True, content=content, metadata={"server": self.server})
        except Exception as exc:
            return ToolResult(ok=False, content=str(exc), metadata={"server": self.server})


class MCPAdapter:
    def __init__(self, registry: MCPRegistry) -> None:
        self.registry = registry

    def tools_for_server(self, server: str) -> list[MCPTool]:
        client = self.registry.get(server)
        return self.tools_from_descriptors(server, client.list_tools())

    def tools_from_descriptors(
        self, server: str, descriptors: list[dict[str, Any]]
    ) -> list[MCPTool]:
        tools: list[MCPTool] = []
        for raw in descriptors:
            name = str(raw["name"])
            spec = ToolSpec(
                name=f"mcp__{server}__{name}",
                description=str(raw.get("description", "")),
                input_schema=dict(raw.get("inputSchema", raw.get("input_schema", {}))),
            )
            tools.append(MCPTool(server, name, spec, self.registry))
        return tools
