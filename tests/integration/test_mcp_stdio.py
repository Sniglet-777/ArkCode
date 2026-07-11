import sys
from pathlib import Path

import pytest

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


def test_failed_replacement_restores_old_client_and_success_closes_it() -> None:
    registry = MCPRegistry()
    tools = ToolRegistry()
    manager = MCPManager(registry, tools)
    server = Path(__file__).parents[1] / "fixtures" / "mcp_stdio_server.py"
    config = StdioServerConfig("fake", (sys.executable, str(server)))
    manager.connect(config)
    old = manager.clients["fake"]

    with pytest.raises(RuntimeError):
        manager.connect(
            StdioServerConfig(
                "fake", (sys.executable, "-c", "raise SystemExit(2)"), timeout=0.2
            )
        )
    assert manager.clients["fake"] is old
    assert registry.get("fake").call_tool("echo", {"text": "old"}) == "old"

    manager.connect(config)
    assert old.process.poll() is not None
    assert registry.get("fake").call_tool("echo", {"text": "new"}) == "new"
    manager.disconnect("fake")
