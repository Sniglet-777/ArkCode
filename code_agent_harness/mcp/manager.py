from __future__ import annotations

import os
import re
import threading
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
        self._lock = threading.RLock()

    def connect(self, config: StdioServerConfig) -> list[str]:
        if not self._name.fullmatch(config.name) or not config.command:
            raise ValueError("Invalid MCP server configuration.")
        with self._lock:
            env = {key: os.environ[key] for key in config.env_allowlist if key in os.environ}
            client = StdioMCPClient(config.command, env, config.timeout)
            previous_client = self.clients.get(config.name)
            registry_snapshot = self.registry.snapshot()
            tools_snapshot = self.tools.snapshot()
            try:
                client.initialize()
                descriptors = client.list_tools()
                replacement = self.registry.snapshot()
                replacement[config.name] = client
                self.registry.replace(replacement)
                tools = MCPAdapter(self.registry).tools_from_descriptors(
                    config.name, descriptors
                )
                self.tools.replace_namespace(f"mcp__{config.name}__", tools)
                self.clients[config.name] = client
            except Exception:
                self.registry.replace(registry_snapshot)
                self.tools.replace(tools_snapshot)
                client.close()
                raise
            if previous_client is not None and previous_client is not client:
                previous_client.close()
            return [str(item["name"]) for item in descriptors]

    def disconnect(self, name: str) -> None:
        with self._lock:
            client = self.clients.pop(name, None)
            self.registry.unregister(name)
            self.tools.replace_namespace(f"mcp__{name}__", [])
            if client is not None:
                client.close()
