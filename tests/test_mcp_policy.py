from pathlib import Path

from code_agent_harness.permissions.decisions import Decision
from code_agent_harness.permissions.policy import PolicyEngine


def test_external_mcp_tool_defaults_to_ask(tmp_path: Path) -> None:
    decision = PolicyEngine(tmp_path).check_tool("mcp__server__delete", {})
    assert decision.decision is Decision.ASK
