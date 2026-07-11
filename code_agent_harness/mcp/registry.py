from __future__ import annotations

from dataclasses import dataclass

from code_agent_harness.mcp.client import MCPClient


@dataclass(frozen=True)
class MCPServerConfig:
    name: str
    command: str = "mock"


class MCPRegistry:
    def __init__(self) -> None:
        self.servers: dict[str, MCPClient] = {}

    def register(self, name: str, client: MCPClient) -> None:
        self.servers[name] = client

    def get(self, name: str) -> MCPClient:
        return self.servers[name]

    def unregister(self, name: str) -> None:
        self.servers.pop(name, None)

    def snapshot(self) -> dict[str, MCPClient]:
        return dict(self.servers)

    def replace(self, servers: dict[str, MCPClient]) -> None:
        self.servers = dict(servers)

    def status(self) -> list[str]:
        return sorted(self.servers)
