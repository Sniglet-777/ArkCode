from __future__ import annotations

from typing import Any

from code_agent_harness.mcp.adapter import MCPAdapter
from code_agent_harness.mcp.mock_server import MockMCPServer
from code_agent_harness.tools.base import ToolContext, ToolEffect, ToolResult


class MCPConnectTool:
    effect = ToolEffect.EXTERNAL
    name = "mcp_connect"
    description = "Connect a mock MCP server and expose its tools."
    input_schema = {
        "type": "object",
        "properties": {"server": {"type": "string"}},
        "required": ["server"],
    }

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if ctx.mcp_registry is None:
            return ToolResult(False, "MCP registry is not configured.")
        server = str(tool_input["server"])
        if server != "mock":
            return ToolResult(False, "Only mock MCP server is supported in the minimal runtime.")
        ctx.mcp_registry.register(server, MockMCPServer())
        tools = MCPAdapter(ctx.mcp_registry).tools_for_server(server)
        return ToolResult(True, "\n".join(tool.name for tool in tools), {"server": server})


class MCPStatusTool:
    effect = ToolEffect.READ
    name = "mcp_status"
    description = "List connected MCP servers."
    input_schema = {"type": "object", "properties": {}}

    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if ctx.mcp_registry is None:
            return ToolResult(False, "MCP registry is not configured.")
        servers = ctx.mcp_registry.status()
        return ToolResult(True, "\n".join(servers) if servers else "(no mcp servers)")
