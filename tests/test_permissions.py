from pathlib import Path

import pytest

from code_agent_harness.permissions.decisions import Decision
from code_agent_harness.permissions.path_policy import PathPolicy
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.permissions.shell_policy import ShellPolicy


# ── PathPolicy: 3 rules ─────────────────────────────────────────────


class TestPathPolicy:
    """Rule 1: sandbox escape · Rule 2: .git write block · Rule 3: .env read block."""

    def test_path_escape_is_denied(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool(
            "write_file", {"path": "../x", "content": "x"},
        )
        assert decision.decision == Decision.DENY
        assert decision.risk == "high"

    def test_path_escape_via_deep_traversal(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool(
            "read_file", {"path": "../../etc/passwd"},
        )
        assert decision.decision == Decision.DENY
        assert decision.risk == "high"

    def test_git_write_is_denied(self, tmp_path: Path) -> None:
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        decision = PolicyEngine(tmp_path).check_tool(
            "write_file", {"path": ".git/config", "content": "x"},
        )
        assert decision.decision == Decision.DENY
        assert "Writing inside .git" in decision.reason
        assert decision.risk == "high"

    def test_git_edit_is_denied(self, tmp_path: Path) -> None:
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        decision = PolicyEngine(tmp_path).check_tool(
            "edit_file", {"path": ".git/HEAD", "old": "x", "new": "y"},
        )
        assert decision.decision == Decision.DENY
        assert decision.risk == "high"

    def test_git_read_is_allowed(self, tmp_path: Path) -> None:
        """Reading .git is not blocked — only writing."""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        decision = PolicyEngine(tmp_path).check_tool(
            "read_file", {"path": ".git/HEAD"},
        )
        assert decision.decision == Decision.ALLOW

    def test_env_read_is_denied(self, tmp_path: Path) -> None:
        (tmp_path / ".env").write_text("SECRET=1")
        decision = PolicyEngine(tmp_path).check_tool(
            "read_file", {"path": ".env"},
        )
        assert decision.decision == Decision.DENY
        assert ".env" in decision.reason
        assert decision.risk == "medium"

    def test_env_write_is_denied(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool(
            "write_file", {"path": ".env", "content": "SECRET=1"},
        )
        assert decision.decision == Decision.DENY

    def test_env_inside_subdir_is_denied(self, tmp_path: Path) -> None:
        sub = tmp_path / "app"
        sub.mkdir()
        (sub / ".env").write_text("x")
        decision = PolicyEngine(tmp_path).check_tool(
            "read_file", {"path": "app/.env"},
        )
        assert decision.decision == Decision.DENY

    def test_normal_path_is_allowed(self, tmp_path: Path) -> None:
        (tmp_path / "main.py").write_text("print('hi')")
        decision = PolicyEngine(tmp_path).check_tool(
            "read_file", {"path": "main.py"},
        )
        assert decision.decision == Decision.ALLOW


# ── ShellPolicy: 12 rules ───────────────────────────────────────────


class TestShellPolicyDestructive:
    """4 destructive tokens → always DENY, risk=high."""

    @pytest.mark.parametrize("command", [
        "rm -rf /",
        "rm -rf / --no-preserve-root",
        "sudo rm -rf /home",
        "rm -rf .",
        "rm -rf ./",
        "rm -rf *",
        "rm -rf ./*",
        "find . -delete",
        "shutdown",
        "shutdown -h now",
        "reboot",
        "sudo reboot",
        "format C:",
        "format D: /fs:ntfs",
    ])
    def test_destructive_command_is_denied(self, command: str) -> None:
        policy = ShellPolicy()
        decision = policy.check(command)
        assert decision.decision == Decision.DENY
        assert decision.risk == "high"

    def test_rm_rf_subpath_is_still_denied(self) -> None:
        """Conservative: 'rm -rf /tmp/mydir' contains token 'rm -rf /' → blocked."""
        policy = ShellPolicy()
        decision = policy.check("rm -rf /tmp/mydir")
        assert decision.decision == Decision.DENY

    @pytest.mark.parametrize("command", [
        "rm file.txt",
        "rm -rf mydir",        # no leading slash → no match
        "format_disk --help",  # "format_disk" ≠ "format " (trailing space)
    ])
    def test_similar_but_safe_commands_are_allowed(self, command: str) -> None:
        """Commands that don't actually contain the destructive tokens."""
        policy = ShellPolicy()
        decision = policy.check(command)
        assert decision.decision in (Decision.ALLOW, Decision.ASK)


class TestShellPolicyInstall:
    """4 install tokens → ASK, risk=medium."""

    @pytest.mark.parametrize("command", [
        "pip install requests",
        "pip install -r requirements.txt",
        "npm install lodash",
        "npm install --save-dev jest",
        "uv add requests",
        "uv add --dev pytest",
        "poetry add requests",
        "poetry add --group dev pytest",
    ])
    def test_install_command_requires_approval(self, command: str) -> None:
        policy = ShellPolicy()
        decision = policy.check(command)
        assert decision.decision == Decision.ASK
        assert decision.risk == "medium"

    @pytest.mark.parametrize("command", [
        "pip list",
        "pip show requests",
        "npm run build",
        "uv pip list",
    ])
    def test_non_install_package_commands_are_allowed(self, command: str) -> None:
        policy = ShellPolicy()
        decision = policy.check(command)
        assert decision.decision == Decision.ALLOW


class TestShellPolicyNetwork:
    """4 network tokens → ASK, risk=medium."""

    @pytest.mark.parametrize("command", [
        "curl https://example.com",
        "curl -o file.zip https://example.com/archive.zip",
        "wget https://example.com/file.tar.gz",
        "wget -O output https://example.com",
        "Invoke-WebRequest -Uri https://example.com",
        "iwr https://example.com",
        "iwr -OutFile page.html https://example.com",
    ])
    def test_network_command_requires_approval(self, command: str) -> None:
        policy = ShellPolicy()
        decision = policy.check(command)
        assert decision.decision == Decision.ASK
        assert decision.risk == "medium"


class TestShellPolicyAllowed:
    """Safe commands → ALLOW."""

    @pytest.mark.parametrize("command", [
        "ls -la",
        "cat main.py",
        "python main.py",
        "git status",
        "echo hello",
        "pytest tests/",
    ])
    def test_safe_command_is_allowed(self, command: str) -> None:
        policy = ShellPolicy()
        decision = policy.check(command)
        assert decision.decision == Decision.ALLOW


# ── PolicyEngine routing & edge cases ────────────────────────────────


class TestPolicyEngineRouting:
    """PolicyEngine routes tools to correct policy; unknown tools get ALLOW."""

    def test_unknown_tool_is_allowed(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool("search_text", {"query": "foo"})
        assert decision.decision == Decision.ALLOW

    def test_malformed_path_input_is_denied(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": 123})
        assert decision.decision == Decision.DENY
        assert decision.risk == "medium"

    def test_malformed_shell_input_is_denied(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool("run_shell", {"command": None})
        assert decision.decision == Decision.DENY
        assert decision.risk == "medium"

    def test_missing_path_key_is_denied(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool("write_file", {"content": "x"})
        assert decision.decision == Decision.DENY

    def test_missing_command_key_is_denied(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool("run_shell", {})
        assert decision.decision == Decision.DENY

    def test_background_run_goes_to_shell_policy(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool(
            "background_run", {"command": "curl https://example.com"},
        )
        assert decision.decision == Decision.ASK
        assert "Network command requires approval" in decision.reason

    @pytest.mark.parametrize("tool_name", ["read_file", "write_file", "edit_file"])
    def test_path_tools_go_to_path_policy(self, tmp_path: Path, tool_name: str) -> None:
        """All three path tools are routed through PathPolicy (escape check)."""
        decision = PolicyEngine(tmp_path).check_tool(tool_name, {"path": "../x"})
        assert decision.decision == Decision.DENY

    def test_case_insensitive_shell_detection(self, tmp_path: Path) -> None:
        decision = PolicyEngine(tmp_path).check_tool(
            "run_shell", {"command": "PIP INSTALL requests"},
        )
        assert decision.decision == Decision.ASK
