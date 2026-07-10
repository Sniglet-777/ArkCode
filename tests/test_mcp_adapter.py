from pathlib import Path

from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.mcp.adapter import MCPAdapter
from code_agent_harness.mcp.mock_server import MockMCPServer
from code_agent_harness.mcp.registry import MCPRegistry
from code_agent_harness.tools.base import ToolContext


def test_mock_mcp_registers_and_calls_tool(tmp_path: Path) -> None:
    registry = MCPRegistry()
    registry.register("mock", MockMCPServer())
    tools = MCPAdapter(registry).tools_for_server("mock")

    assert tools[0].name == "mcp__mock__echo"
    result = tools[0].run({"text": "hello"}, ToolContext(LocalEnvironment(tmp_path)))
    assert result.ok is True
    assert result.content == "hello"
