from __future__ import annotations

import os
import re
from dataclasses import dataclass

from code_agent_harness.mcp.adapter import MCPAdapter
from code_agent_harness.mcp.registry import MCPRegistry
from code_agent_harness.mcp.transports.stdio import StdioMCPClient
from code_agent_harness.tools.registry import ToolRegistry


@dataclass(frozen=True)
class StdioServerConfig:
    name: str
    command: tuple[str, ...]
    env_allowlist: tuple[str, ...] = ("PATH",)
    timeout: float = 5


class MCPManager:
    _name = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")

    def __init__(self, registry: MCPRegistry, tools: ToolRegistry) -> None:
        self.registry = registry
        self.tools = tools
        self.clients: dict[str, StdioMCPClient] = {}

    def connect(self, config: StdioServerConfig) -> list[str]:
        if not self._name.fullmatch(config.name) or not config.command:
            raise ValueError("Invalid MCP server configuration.")
        env = {key: os.environ[key] for key in config.env_allowlist if key in os.environ}
        client = StdioMCPClient(config.command, env, config.timeout)
        previous_client = self.clients.get(config.name)
        previous_registry = self.registry.servers.get(config.name)
        previous_tools = dict(self.tools._tools)
        try:
            client.initialize()
            descriptors = client.list_tools()
            self.registry.register(config.name, client)
            tools = MCPAdapter(self.registry).tools_for_server(config.name)
            self.tools.replace_namespace(f"mcp__{config.name}__", tools)
        except Exception:
            client.close()
            if previous_registry is None:
                self.registry.unregister(config.name)
            else:
                self.registry.register(config.name, previous_registry)
            self.tools._tools = previous_tools
            raise
        self.clients[config.name] = client
        if previous_client is not None and previous_client is not client:
            previous_client.close()
        return [str(item["name"]) for item in descriptors]

    def disconnect(self, name: str) -> None:
        client = self.clients.pop(name, None)
        if client is not None:
            client.close()
        self.registry.unregister(name)
        self.tools.replace_namespace(f"mcp__{name}__", [])
