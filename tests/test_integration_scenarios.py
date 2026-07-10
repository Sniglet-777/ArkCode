"""集成测试：用 FakeLLMClient 模拟真实 Agent 交互场景。

每个测试用例模拟一个典型使用场景，验证工具链、权限、钩子等协作正确。
"""

from __future__ import annotations

from pathlib import Path

from code_agent_harness.cli import build_loop
from code_agent_harness.llm.base import LLMResponse, ToolCall
from code_agent_harness.runtime.models import AgentTurnResult


# ─────────────────────────────────────────────
# 场景 1：读取文件 + 搜索 + 编辑（代码修复）
# ─────────────────────────────────────────────

def test_scenario_fix_bug_in_file(tmp_path: Path) -> None:
    """模拟：用户要求修复一个 Python 文件中的 bug。
    Agent 读取文件 → 搜索相关内容 → 编辑修复。
    """
    # 准备工作区文件
    src = tmp_path / "calculator.py"
    src.write_text("def add(a, b):\n    return a - b  # bug: should be +\n")

    loop = build_loop(tmp_path)
    loop.llm.responses.clear()

    # 第 1 轮：LLM 决定先读文件
    loop.llm.responses.append(LLMResponse(
        text="让我先看看代码。",
        tool_calls=[ToolCall(id="t1", name="read_file", input={"path": "calculator.py"})],
    ))
    # 第 2 轮：LLM 决定编辑修复
    loop.llm.responses.append(LLMResponse(
        text="找到 bug 了，`return a - b` 应该是 `return a + b`。",
        tool_calls=[ToolCall(id="t2", name="edit_file", input={
            "path": "calculator.py",
            "old_text": "return a - b  # bug: should be +",
            "new_text": "return a + b  # fixed",
        })],
    ))
    # 第 3 轮：LLM 给出最终回答
    loop.llm.responses.append(LLMResponse(text="已修复！`add` 函数现在正确返回 `a + b`。"))

    result = loop.run_turn("修复 calculator.py 中 add 函数的 bug，它把加法写成了减法")

    assert result.stopped is True
    assert "修复" in result.text or "fixed" in result.text.lower()
    # 验证文件确实被修改了
    assert "return a + b" in src.read_text()


# ─────────────────────────────────────────────
# 场景 2：创建新文件
# ─────────────────────────────────────────────

def test_scenario_create_new_file(tmp_path: Path) -> None:
    """模拟：用户要求创建一个配置文件。"""
    loop = build_loop(tmp_path)
    loop.llm.responses.clear()

    loop.llm.responses.append(LLMResponse(
        text="好的，我来创建配置文件。",
        tool_calls=[ToolCall(id="t1", name="write_file", input={
            "path": "config.json",
            "content": '{"debug": true, "port": 8080}',
        })],
    ))
    loop.llm.responses.append(LLMResponse(text="已创建 config.json。"))

    result = loop.run_turn("创建一个 config.json，包含 debug=true 和 port=8080")

    assert result.stopped is True
    config_file = tmp_path / "config.json"
    assert config_file.exists()
    assert "8080" in config_file.read_text()


# ─────────────────────────────────────────────
# 场景 3：Shell 命令执行
# ─────────────────────────────────────────────

def test_scenario_run_shell_command(tmp_path: Path) -> None:
    """模拟：用户要求查看 Python 版本。"""
    loop = build_loop(tmp_path)
    loop.llm.responses.clear()

    loop.llm.responses.append(LLMResponse(
        text="让我检查 Python 版本。",
        tool_calls=[ToolCall(id="t1", name="run_shell", input={
            "command": "python --version",
        })],
    ))
    loop.llm.responses.append(LLMResponse(text="Python 版本已确认。"))

    result = loop.run_turn("检查当前 Python 版本")

    assert result.stopped is True
    # 验证 LLM 收到了 shell 输出
    assert len(loop.llm.requests) >= 2


# ─────────────────────────────────────────────
# 场景 4：权限拒绝（写 .env 文件）
# ─────────────────────────────────────────────

def test_scenario_permission_denied_for_env_file(tmp_path: Path) -> None:
    """模拟：Agent 尝试写入 .env 文件被权限策略拒绝。"""
    loop = build_loop(tmp_path)
    loop.llm.responses.clear()

    loop.llm.responses.append(LLMResponse(
        text="写入环境变量文件。",
        tool_calls=[ToolCall(id="t1", name="write_file", input={
            "path": ".env",
            "content": "SECRET_KEY=abc123",
        })],
    ))
    # LLM 看到拒绝后给出最终回复
    loop.llm.responses.append(LLMResponse(text="无法写入 .env 文件，这是被禁止的。"))

    result = loop.run_turn("把 SECRET_KEY=abc123 写入 .env 文件")

    assert result.stopped is True
    env_file = tmp_path / ".env"
    assert not env_file.exists(), ".env 文件不应被创建"


# ─────────────────────────────────────────────
# 场景 5：Hook 阻断危险操作
# ─────────────────────────────────────────────

def test_scenario_hook_blocks_dangerous_tool(tmp_path: Path) -> None:
    """模拟：PreToolUse 钩子阻断对敏感文件的读取。"""
    from code_agent_harness.hooks.payloads import HookResult, HookType

    loop = build_loop(tmp_path)
    # 注册一个阻断 read_file 的钩子
    loop.hooks.register(
        HookType.PRE_TOOL_USE, "read_file",
        lambda _: HookResult(allow=False, reason="敏感文件，禁止读取"),
    )
    loop.llm.responses.clear()

    loop.llm.responses.append(LLMResponse(
        text="读取密钥文件。",
        tool_calls=[ToolCall(id="t1", name="read_file", input={"path": "secrets.json"})],
    ))
    loop.llm.responses.append(LLMResponse(text="读取被拒绝。"))

    result = loop.run_turn("读取 secrets.json 的内容")

    assert result.stopped is True


# ─────────────────────────────────────────────
# 场景 6：多工具组合（搜索 → 读取 → 编辑）
# ─────────────────────────────────────────────

def test_scenario_search_then_edit(tmp_path: Path) -> None:
    """模拟：搜索所有 TODO 注释，然后逐个修复。"""
    (tmp_path / "a.py").write_text("# TODO: fix this\nprint('hello')\n")
    (tmp_path / "b.py").write_text("x = 1\n# TODO: remove this\n")

    loop = build_loop(tmp_path)
    loop.llm.responses.clear()

    # 第 1 轮：搜索 TODO
    loop.llm.responses.append(LLMResponse(
        text="搜索所有 TODO。",
        tool_calls=[ToolCall(id="t1", name="search_text", input={
            "pattern": "TODO",
        })],
    ))
    # 第 2 轮：编辑 a.py
    loop.llm.responses.append(LLMResponse(
        text="修复 a.py 的 TODO。",
        tool_calls=[ToolCall(id="t2", name="edit_file", input={
            "path": "a.py",
            "old_text": "# TODO: fix this",
            "new_text": "# FIXED: done",
        })],
    ))
    # 第 3 轮：编辑 b.py
    loop.llm.responses.append(LLMResponse(
        text="修复 b.py 的 TODO。",
        tool_calls=[ToolCall(id="t3", name="edit_file", input={
            "path": "b.py",
            "old_text": "# TODO: remove this",
            "new_text": "",
        })],
    ))
    loop.llm.responses.append(LLMResponse(text="所有 TODO 已修复。"))

    result = loop.run_turn("找到并修复所有 TODO 注释")

    assert result.stopped is True


# ─────────────────────────────────────────────
# 场景 7：MCP 工具集成
# ─────────────────────────────────────────────

def test_scenario_mcp_tool_usage(tmp_path: Path) -> None:
    """模拟：连接 Mock MCP 服务器并使用其 echo 工具。"""
    from code_agent_harness.cli import render_command

    loop = build_loop(tmp_path)

    # 先通过斜杠命令连接 MCP
    output = render_command(loop, "/mcp connect mock")
    assert "mcp__mock__echo" in (output or "")

    # 模拟 LLM 使用 MCP 工具
    loop.llm.responses.clear()
    loop.llm.responses.append(LLMResponse(
        text="调用 echo 工具。",
        tool_calls=[ToolCall(id="t1", name="mcp__mock__echo", input={
            "message": "hello from test",
        })],
    ))
    loop.llm.responses.append(LLMResponse(text="echo 完成。"))

    result = loop.run_turn("使用 echo 工具发送 'hello from test'")

    assert result.stopped is True


# ─────────────────────────────────────────────
# 场景 8：后台任务
# ─────────────────────────────────────────────

def test_scenario_background_job(tmp_path: Path) -> None:
    """模拟：启动后台任务并检查状态。"""
    loop = build_loop(tmp_path)
    loop.llm.responses.clear()

    # 启动后台任务
    loop.llm.responses.append(LLMResponse(
        text="启动后台任务。",
        tool_calls=[ToolCall(id="t1", name="background_run", input={
            "command": "echo done",
        })],
    ))
    loop.llm.responses.append(LLMResponse(text="后台任务已启动。"))

    result = loop.run_turn("在后台运行 echo done")

    assert result.stopped is True

    # 检查后台任务列表
    from code_agent_harness.cli import render_command
    jobs_output = render_command(loop, "/jobs")
    assert jobs_output is not None


# ─────────────────────────────────────────────
# 场景 9：持久化任务管理
# ─────────────────────────────────────────────

def test_scenario_task_lifecycle(tmp_path: Path) -> None:
    """模拟：创建任务 → 更新状态 → 查看列表。"""
    loop = build_loop(tmp_path)
    loop.llm.responses.clear()

    # 创建任务
    loop.llm.responses.append(LLMResponse(
        text="创建任务。",
        tool_calls=[ToolCall(id="t1", name="task_create", input={
            "title": "修复登录 bug",
            "description": "用户登录时返回 500 错误",
        })],
    ))
    # 更新状态
    loop.llm.responses.append(LLMResponse(
        text="更新任务状态。",
        tool_calls=[ToolCall(id="t2", name="task_update", input={
            "task_id": "task-001",
            "status": "in_progress",
        })],
    ))
    loop.llm.responses.append(LLMResponse(text="任务已创建并更新。"))

    result = loop.run_turn("创建一个任务：修复登录 bug，然后标记为进行中")

    assert result.stopped is True

    # 验证任务列表
    from code_agent_harness.cli import render_command
    tasks_output = render_command(loop, "/tasks")
    assert "task" in (tasks_output or "").lower()


# ─────────────────────────────────────────────
# 场景 10：错误恢复（工具执行失败）
# ─────────────────────────────────────────────

def test_scenario_tool_failure_recovery(tmp_path: Path) -> None:
    """模拟：读取不存在的文件，LLM 改用其他策略。"""
    loop = build_loop(tmp_path)
    loop.llm.responses.clear()

    # 第 1 轮：尝试读取不存在的文件
    loop.llm.responses.append(LLMResponse(
        text="读取配置文件。",
        tool_calls=[ToolCall(id="t1", name="read_file", input={"path": "nonexistent.txt"})],
    ))
    # 第 2 轮：LLM 看到错误后改为列出文件
    loop.llm.responses.append(LLMResponse(
        text="文件不存在，让我看看有哪些文件。",
        tool_calls=[ToolCall(id="t2", name="list_files", input={})],
    ))
    # 第 3 轮：最终回答
    loop.llm.responses.append(LLMResponse(text="工作区是空的，没有找到配置文件。"))

    result = loop.run_turn("读取配置文件 config.txt")

    assert result.stopped is True
    assert "没有" in result.text or "空" in result.text or "not" in result.text.lower()
