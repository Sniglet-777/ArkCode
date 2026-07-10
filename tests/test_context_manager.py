from pathlib import Path

from code_agent_harness.context.manager import ContextManager
from code_agent_harness.llm.base import Message, ToolSpec


def test_context_manager_truncates_old_large_tool_result(tmp_path: Path) -> None:
    manager = ContextManager(tmp_path, "fake")
    messages = [Message("tool", f"{index}:" + "x" * 20_000) for index in range(5)]

    request = manager.build_request(messages, [ToolSpec("read_file", "read", {})])

    assert "[truncated]" in request.messages[0].content
    assert "[truncated]" not in request.messages[-1].content
    assert "code agent runtime" in request.system


def test_repo_map_is_injected(tmp_path: Path) -> None:
    source = "class A:\n    pass\n\ndef f(x):\n    return x\n"
    (tmp_path / "sample.py").write_text(source, encoding="utf-8")
    manager = ContextManager(tmp_path, "fake")

    request = manager.build_request([], [])

    assert "class A" in request.system
    assert "def f" in request.system
