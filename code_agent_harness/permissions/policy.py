from __future__ import annotations

from pathlib import Path

from code_agent_harness.permissions.decisions import Decision, PolicyDecision
from code_agent_harness.permissions.path_policy import PathPolicy
from code_agent_harness.permissions.shell_policy import ShellPolicy


class PolicyEngine:
    """权限策略引擎：根据工具类型路由到对应的策略检查。

    路径类工具（read/write/edit_file）→ PathPolicy（工作区沙箱 + .git/.env 保护）
    Shell 类工具（run_shell）→ ShellPolicy（危险命令检测 + 安装确认）
    其他工具 → 默认 ALLOW
    """

    def __init__(self, workspace: Path) -> None:
        self.path_policy = PathPolicy(workspace)
        self.shell_policy = ShellPolicy()

    def check_tool(self, tool_name: str, tool_input: dict[str, object]) -> PolicyDecision:
        if tool_name in {"read_file", "write_file", "edit_file"}:
            raw_path = tool_input.get("path")
            if not isinstance(raw_path, str):
                return PolicyDecision(Decision.DENY, "Tool input requires string path.", "medium")
            return self.path_policy.check(raw_path, write=tool_name != "read_file")
        if tool_name in {"run_shell", "background_run"}:
            command = tool_input.get("command")
            if not isinstance(command, str):
                return PolicyDecision(Decision.DENY, "Shell tool requires command.", "medium")
            return self.shell_policy.check(command)
        return PolicyDecision(Decision.ALLOW, "Tool allowed.")
