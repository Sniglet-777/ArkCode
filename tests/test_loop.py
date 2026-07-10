from pathlib import Path

from code_agent_harness.context.manager import ContextManager
from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.llm.base import LLMResponse, ToolCall
from code_agent_harness.llm.fake_client import FakeLLMClient
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.persistence.transcript import TranscriptStore
from code_agent_harness.runtime.loop import AgentLoop
from code_agent_harness.runtime.session import AgentSession
from code_agent_harness.tools.base import ToolContext
from code_agent_harness.tools.builtin import register_builtin_tools
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def test_agent_loop_runs_tool_call_then_final_answer(tmp_path: Path) -> None:
    (tmp_path / "hello.txt").write_text("hello", encoding="utf-8")
    env = LocalEnvironment(tmp_path)
    registry = ToolRegistry()
    registry.register_many(register_builtin_tools())
    hooks = HookManager()
    transcript = TranscriptStore(tmp_path, "sess_test")
    dispatcher = ToolDispatcher(
        registry,
        ToolContext(env),
        PolicyEngine(tmp_path),
        hooks,
        transcript,
    )
    context = ContextManager(tmp_path, "fake-model")
    llm = FakeLLMClient(
        [
            LLMResponse(tool_calls=[ToolCall("call_1", "read_file", {"path": "hello.txt"})]),
            LLMResponse(text="Read hello."),
        ]
    )
    loop = AgentLoop(
        llm,
        context,
        dispatcher,
        registry,
        hooks,
        transcript,
        AgentSession("sess_test"),
    )

    result = loop.run_turn("read hello")

    assert result.text == "Read hello."
    assert result.stopped is True
    assert any(event.type == "tool_result" for event in transcript.read_events())
