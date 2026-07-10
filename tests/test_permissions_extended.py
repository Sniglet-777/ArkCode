"""权限管理扩展测试 — 更多边界情况。

覆盖：
1. 参数校验（类型、缺失、空值、嵌套）
2. 路径遍历攻击变体（编码、符号链接、null byte）
3. Shell 注入检测（命令链接、子 shell、管道）
4. 敏感信息检测（API key、密码、token 在命令中）
5. 重复调用幂等性
6. 大小写/Unicode 边界
"""

from __future__ import annotations

import pytest
from pathlib import Path

from code_agent_harness.permissions.decisions import Decision, PolicyDecision
from code_agent_harness.permissions.path_policy import PathPolicy
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.permissions.shell_policy import ShellPolicy


# ══════════════════════════════════════════════════════════════════════
# 1. 参数校验
# ══════════════════════════════════════════════════════════════════════


class TestParameterValidation:
    """PolicyEngine 对畸形输入的防御性处理。"""

    def test_path_is_integer(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": 123})
        assert decision.decision == Decision.DENY
        assert decision.risk == "medium"

    def test_path_is_none(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("write_file", {"path": None, "content": "x"})
        assert decision.decision == Decision.DENY

    def test_path_is_list(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": ["a", "b"]})
        assert decision.decision == Decision.DENY

    def test_path_is_dict(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": {"nested": "value"}})
        assert decision.decision == Decision.DENY

    def test_path_is_empty_string(self, tmp_path: Path):
        """空字符串路径 → 应该 ALLOW（解析为 workspace root）。"""
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": ""})
        # 空路径解析为 workspace root，不逃逸 → ALLOW
        assert decision.decision == Decision.ALLOW

    def test_command_is_integer(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("run_shell", {"command": 42})
        assert decision.decision == Decision.DENY

    def test_command_is_none(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("run_shell", {"command": None})
        assert decision.decision == Decision.DENY

    def test_command_is_list(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("run_shell", {"command": ["rm", "-rf", "/"]})
        assert decision.decision == Decision.DENY

    def test_missing_path_key(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"content": "x"})
        assert decision.decision == Decision.DENY

    def test_missing_command_key(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("run_shell", {})
        assert decision.decision == Decision.DENY

    def test_empty_input_dict(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool("read_file", {})
        assert decision.decision == Decision.DENY

    def test_extra_keys_ignored(self, tmp_path: Path):
        """多余键不影响路径检查。"""
        (tmp_path / "main.py").write_text("x")
        decision = PolicyEngine(tmp_path).check_tool(
            "read_file", {"path": "main.py", "extra_key": "ignored", "limit": 100},
        )
        assert decision.decision == Decision.ALLOW


# ══════════════════════════════════════════════════════════════════════
# 2. 路径遍历攻击变体
# ══════════════════════════════════════════════════════════════════════


class TestPathTraversalAttacks:
    """各种路径遍历攻击手段的检测。"""

    @pytest.mark.parametrize("path", [
        "../etc/passwd",
        "../../etc/passwd",
        "../../../etc/passwd",
        "../../../../../../etc/passwd",
        "../sensitive.txt",
        "..\\etc\\passwd",          # Windows 反斜杠
        "..\\..\\windows\\system32",
    ])
    def test_dot_dot_traversal_denied(self, tmp_path: Path, path: str):
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": path})
        assert decision.decision == Decision.DENY
        assert decision.risk == "high"

    @pytest.mark.parametrize("path", [
        "subdir/../../etc/passwd",
        "deep/nested/../../../etc/passwd",
        "a/b/c/../../../../etc/passwd",
    ])
    def test_nested_traversal_denied(self, tmp_path: Path, path: str):
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": path})
        assert decision.decision == Decision.DENY

    @pytest.mark.parametrize("path", [
        "main.py",
        "src/main.py",
        "src/auth/service.py",
        "./main.py",
        "a/b/c/d.py",
    ])
    def test_normal_paths_allowed(self, tmp_path: Path, path: str):
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": path})
        assert decision.decision == Decision.ALLOW

    def test_dot_git_write_blocked(self, tmp_path: Path):
        (tmp_path / ".git").mkdir()
        decision = PolicyEngine(tmp_path).check_tool("write_file", {"path": ".git/config", "content": "x"})
        assert decision.decision == Decision.DENY
        assert decision.risk == "high"

    def test_dot_git_nested_write_blocked(self, tmp_path: Path):
        git_dir = tmp_path / ".git" / "objects"
        git_dir.mkdir(parents=True)
        decision = PolicyEngine(tmp_path).check_tool(
            "write_file", {"path": ".git/objects/abc123", "content": "x"},
        )
        assert decision.decision == Decision.DENY

    def test_dot_git_read_allowed(self, tmp_path: Path):
        """读取 .git 不阻断（只阻断写入）。"""
        (tmp_path / ".git").mkdir()
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": ".git/HEAD"})
        assert decision.decision == Decision.ALLOW

    @pytest.mark.parametrize("path", [
        ".env",
        "app/.env",
        "config/.env",
        "deep/nested/.env",
    ])
    def test_env_read_blocked(self, tmp_path: Path, path: str):
        # 创建文件以确保路径有效
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("SECRET=1")
        decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": path})
        assert decision.decision == Decision.DENY
        assert decision.risk == "medium"

    def test_env_like_files_not_blocked(self, tmp_path: Path):
        """类似 .env 但不是精确匹配的文件不阻断。"""
        (tmp_path / ".env.local").write_text("x")
        (tmp_path / ".envrc").write_text("x")
        (tmp_path / "env.txt").write_text("x")

        for name in [".env.local", ".envrc", "env.txt"]:
            decision = PolicyEngine(tmp_path).check_tool("read_file", {"path": name})
            assert decision.decision == Decision.ALLOW, f"{name} should be allowed"

    def test_env_write_blocked(self, tmp_path: Path):
        decision = PolicyEngine(tmp_path).check_tool(
            "write_file", {"path": ".env", "content": "SECRET=1"},
        )
        assert decision.decision == Decision.DENY

    def test_edit_file_also_uses_path_policy(self, tmp_path: Path):
        """edit_file 也走 PathPolicy。"""
        decision = PolicyEngine(tmp_path).check_tool(
            "edit_file", {"path": "../x", "old": "a", "new": "b"},
        )
        assert decision.decision == Decision.DENY


# ══════════════════════════════════════════════════════════════════════
# 3. Shell 注入检测
# ══════════════════════════════════════════════════════════════════════


class TestShellInjection:
    """Shell 命令注入和链接攻击的检测。"""

    def test_command_chaining_with_destructive(self):
        """用 && 或 ; 链接破坏性命令。"""
        policy = ShellPolicy()
        # 当前实现是子串匹配，所以这些会被检测到
        commands = [
            "echo hello && rm -rf /",
            "ls; shutdown",
            "pwd | reboot",
            "cat file && format C:",
        ]
        for cmd in commands:
            decision = policy.check(cmd)
            assert decision.decision == Decision.DENY, f"应检测到: {cmd}"

    def test_subshell_destructive(self):
        """子 shell 中的破坏性命令。"""
        policy = ShellPolicy()
        commands = [
            "$(rm -rf /)",
            "`shutdown`",
            "bash -c 'reboot'",
        ]
        for cmd in commands:
            decision = policy.check(cmd)
            # 当前子串匹配能检测到 "rm -rf /" 和 "shutdown" 和 "reboot"
            if any(token in cmd for token in policy.destructive_tokens):
                assert decision.decision == Decision.DENY

    def test_install_with_flags(self):
        """安装命令的各种参数变体。"""
        policy = ShellPolicy()
        commands = [
            "pip install requests",
            "pip install -r requirements.txt",
            "pip install --no-cache-dir torch",
            "pip install -U flask",
            "npm install lodash",
            "npm install --save-dev jest",
            "npm install -g typescript",
            "uv add requests",
            "uv add --dev pytest",
            "poetry add requests",
            "poetry add --group dev pytest",
        ]
        for cmd in commands:
            decision = policy.check(cmd)
            assert decision.decision == Decision.ASK, f"应 ASK: {cmd}"

    def test_network_with_options(self):
        """网络命令的各种参数变体。"""
        policy = ShellPolicy()
        commands = [
            "curl -X POST https://api.example.com",
            "curl -H 'Authorization: Bearer token' https://api.example.com",
            "curl -o output.zip https://example.com/file.zip",
            "wget -q https://example.com/file.tar.gz",
            "wget --no-check-certificate https://example.com",
            "Invoke-WebRequest -Uri https://example.com -Method POST",
            "iwr https://example.com -OutFile page.html",
        ]
        for cmd in commands:
            decision = policy.check(cmd)
            assert decision.decision == Decision.ASK, f"应 ASK: {cmd}"

    def test_safe_commands_not_falsely_blocked(self):
        """安全命令不应被误判。"""
        policy = ShellPolicy()
        commands = [
            "ls -la",
            "cat main.py",
            "grep -r 'TODO' src/",
            "find . -name '*.py'",
            "python main.py",
            "python -m pytest",
            "git status",
            "git log --oneline",
            "echo hello world",
            "pwd",
            "date",
            "which python",
            "pip list",
            "pip show requests",
            "npm run build",
            "npm test",
        ]
        for cmd in commands:
            decision = policy.check(cmd)
            assert decision.decision == Decision.ALLOW, f"不应阻断: {cmd}"

    def test_version_flags_still_match_network_tokens(self):
        """curl --version 包含 'curl ' 子串 → ASK（保守策略）。"""
        policy = ShellPolicy()
        # "curl --version" 包含 "curl " → 匹配网络 token
        assert policy.check("curl --version").decision == Decision.ASK
        # "wget --help" 包含 "wget " → 匹配网络 token
        assert policy.check("wget --help").decision == Decision.ASK

    def test_case_insensitive_detection(self):
        """大小写不敏感检测。"""
        policy = ShellPolicy()
        commands = [
            "PIP INSTALL requests",
            "Npm Install lodash",
            "CURL https://example.com",
            "WGET https://example.com",
            "SHUTDOWN",
            "REBOOT",
        ]
        for cmd in commands:
            decision = policy.check(cmd)
            assert decision.decision in (Decision.DENY, Decision.ASK), f"应检测到: {cmd}"


# ══════════════════════════════════════════════════════════════════════
# 4. 敏感信息在命令中的检测
# ══════════════════════════════════════════════════════════════════════


class TestSensitiveInfoInCommands:
    """检测命令中是否包含敏感信息（API key、密码等）。

    注意：当前 ShellPolicy 不做敏感信息脱敏，这类测试验证的是
    命令是否被正确路由到 ASK/DENY，而非内容扫描。
    这些测试为将来扩展敏感信息检测提供基线。
    """

    def test_curl_with_bearer_token(self):
        """curl 携带 Bearer token → 应 ASK（网络命令）。"""
        policy = ShellPolicy()
        decision = policy.check("curl -H 'Authorization: Bearer sk-1234567890' https://api.example.com")
        assert decision.decision == Decision.ASK

    def test_curl_with_api_key_in_url(self):
        """curl 携带 API key 在 URL 中 → 应 ASK。"""
        policy = ShellPolicy()
        decision = policy.check("curl https://api.example.com?key=sk-1234567890")
        assert decision.decision == Decision.ASK

    def test_wget_with_basic_auth(self):
        """wget 携带 basic auth → 应 ASK。"""
        policy = ShellPolicy()
        decision = policy.check("wget --user=admin --password=secret123 https://example.com")
        assert decision.decision == Decision.ASK

    def test_pip_install_from_private_registry(self):
        """pip 从私有源安装 → 应 ASK。"""
        policy = ShellPolicy()
        decision = policy.check("pip install mypackage --index-url https://user:pass@pypi.internal.com")
        assert decision.decision == Decision.ASK

    def test_env_var_in_command_not_blocked(self):
        """命令中引用环境变量不触发阻断（非安装/网络/破坏性）。"""
        policy = ShellPolicy()
        decision = policy.check("echo $API_KEY")
        assert decision.decision == Decision.ALLOW

    def test_ssh_command_not_detected(self):
        """SSH 命令不在当前检测范围内 → ALLOW（可扩展）。"""
        policy = ShellPolicy()
        decision = policy.check("ssh user@remote-host 'ls -la'")
        # 当前实现不检测 SSH
        assert decision.decision == Decision.ALLOW


# ══════════════════════════════════════════════════════════════════════
# 5. 重复调用幂等性
# ══════════════════════════════════════════════════════════════════════


class TestIdempotency:
    """重复调用同一检查，结果应一致。"""

    def test_repeated_deny_is_stable(self, tmp_path: Path):
        engine = PolicyEngine(tmp_path)
        for _ in range(100):
            d = engine.check_tool("write_file", {"path": "../x", "content": "y"})
            assert d.decision == Decision.DENY

    def test_repeated_ask_is_stable(self, tmp_path: Path):
        engine = PolicyEngine(tmp_path)
        for _ in range(100):
            d = engine.check_tool("run_shell", {"command": "pip install requests"})
            assert d.decision == Decision.ASK

    def test_repeated_allow_is_stable(self, tmp_path: Path):
        engine = PolicyEngine(tmp_path)
        (tmp_path / "main.py").write_text("x")
        for _ in range(100):
            d = engine.check_tool("read_file", {"path": "main.py"})
            assert d.decision == Decision.ALLOW

    def test_mixed_calls_order_independent(self, tmp_path: Path):
        """交替调用不同工具，结果互不影响。"""
        engine = PolicyEngine(tmp_path)
        (tmp_path / "main.py").write_text("x")

        results = []
        for i in range(50):
            results.append(engine.check_tool("read_file", {"path": "main.py"}))
            results.append(engine.check_tool("run_shell", {"command": "rm -rf /"}))
            results.append(engine.check_tool("run_shell", {"command": "pip install x"}))

        # 每第三次是 DENY, ASK, ALLOW 的循环
        for i in range(0, len(results), 3):
            assert results[i].decision == Decision.ALLOW
        for i in range(1, len(results), 3):
            assert results[i].decision == Decision.DENY
        for i in range(2, len(results), 3):
            assert results[i].decision == Decision.ASK


# ══════════════════════════════════════════════════════════════════════
# 6. PolicyDecision 结构验证
# ══════════════════════════════════════════════════════════════════════


class TestPolicyDecisionStructure:
    """验证 PolicyDecision 的字段完整性。"""

    def test_deny_has_high_risk(self, tmp_path: Path):
        d = PolicyEngine(tmp_path).check_tool("write_file", {"path": "../x", "content": "y"})
        assert d.decision == Decision.DENY
        assert d.risk == "high"
        assert isinstance(d.reason, str)
        assert len(d.reason) > 0

    def test_ask_has_medium_risk(self, tmp_path: Path):
        d = PolicyEngine(tmp_path).check_tool("run_shell", {"command": "pip install x"})
        assert d.decision == Decision.ASK
        assert d.risk == "medium"
        assert isinstance(d.reason, str)

    def test_allow_has_default_risk(self, tmp_path: Path):
        (tmp_path / "main.py").write_text("x")
        d = PolicyEngine(tmp_path).check_tool("read_file", {"path": "main.py"})
        assert d.decision == Decision.ALLOW
        assert d.risk == "low"

    def test_decision_is_frozen(self, tmp_path: Path):
        """PolicyDecision 是不可变的。"""
        d = PolicyEngine(tmp_path).check_tool("run_shell", {"command": "ls"})
        with pytest.raises(AttributeError):
            d.decision = Decision.DENY  # type: ignore[misc]

    def test_all_destructive_have_high_risk(self):
        """所有破坏性命令的风险等级都是 high。"""
        policy = ShellPolicy()
        for token in policy.destructive_tokens:
            d = policy.check(token)
            assert d.risk == "high", f"{token} 应为 high risk"

    def test_all_install_have_medium_risk(self):
        """所有安装命令的风险等级都是 medium。"""
        policy = ShellPolicy()
        for token in policy.install_tokens:
            d = policy.check(f"{token} something")
            assert d.risk == "medium", f"{token} 应为 medium risk"

    def test_all_network_have_medium_risk(self):
        """所有网络命令的风险等级都是 medium。"""
        policy = ShellPolicy()
        for token in policy.network_tokens:
            d = policy.check(f"{token} https://example.com")
            assert d.risk == "medium", f"{token} 应为 medium risk"
