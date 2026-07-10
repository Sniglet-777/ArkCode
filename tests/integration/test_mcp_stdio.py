import sys
from pathlib import Path

from code_agent_harness.mcp.manager import MCPManager, StdioServerConfig
from code_agent_harness.mcp.registry import MCPRegistry
from code_agent_harness.tools.registry import ToolRegistry


def test_stdio_discovery_call_and_disconnect(tmp_path: Path) -> None:
    del tmp_path
    registry = MCPRegistry()
    tools = ToolRegistry()
    manager = MCPManager(registry, tools)
    server = Path(__file__).parents[1] / "fixtures" / "mcp_stdio_server.py"

    names = manager.connect(StdioServerConfig("fake", (sys.executable, str(server))))
    tool = tools.get("mcp__fake__echo")

    assert names == ["echo"]
    assert tool is not None
    assert registry.get("fake").call_tool("echo", {"text": "ok"}) == "ok"
    manager.disconnect("fake")
    assert tools.get("mcp__fake__echo") is None
