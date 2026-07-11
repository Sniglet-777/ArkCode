from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import pytest

from code_agent_harness.agents import AgentResult, AgentSpec, AgentSupervisor
from code_agent_harness.agents.worker import AutonomousWorker, WorkerPolicy
from code_agent_harness.environment.base import ProcessResult
from code_agent_harness.environment.docker import DockerEnvironment
from code_agent_harness.environment.sandbox_config import SandboxConfig
from code_agent_harness.llm.models import LLMRequest, LLMResponse, Message, ToolResultBlock
from code_agent_harness.llm.openai_client import _messages_to_openai
from code_agent_harness.mcp.transports.stdio import StdioMCPClient
from code_agent_harness.runtime.execution_scope import ExecutionScope
from code_agent_harness.runtime.factory import FeatureSet, HarnessFactory
from code_agent_harness.scheduler.parser import cron_matches
from code_agent_harness.tasks.store import TaskStore, VersionConflict
from code_agent_harness.context.sources import ContextSection, TrustLevel, render_sections


def test_scope_limits_turns_and_effect_dispatch(tmp_path: Path) -> None:
    from unittest.mock import Mock
    from code_agent_harness.llm.fake_client import FakeLLMClient
    from code_agent_harness.runtime.loop import AgentLoop
    from code_agent_harness.runtime.session import AgentSession

    llm = FakeLLMClient([LLMResponse(text="again", stop_reason="max_tokens")])
    context = Mock()
    context.root = tmp_path
    context.compact_messages.side_effect = lambda value: value
    context.build_request.side_effect = lambda messages, tools: LLMRequest(
        model="fake", system="", messages=messages, tools=tools, max_tokens=10
    )
    dispatcher = Mock()
    registry = Mock()
    registry.list_specs.return_value = []
    hooks = Mock()
    hooks.run.return_value = []
    transcript = Mock()
    scope = ExecutionScope("s", "child", tmp_path, frozenset({"read"}), 1, 1)
    loop = AgentLoop(llm, context, dispatcher, registry, hooks, transcript,
                     session=AgentSession(), max_turns=10, scope=scope)
    result = loop.continue_until_stop()
    assert result.reason.value == "turn_budget"
    assert len(llm.requests) == 1


def test_openai_uses_compacted_legacy_blocks() -> None:
    message = Message("tool", "small", blocks=(ToolResultBlock("x", "OLD"),))
    message.raw_content_blocks = [{"type": "tool_result", "tool_use_id": "x", "content": "NEW"}]
    output = _messages_to_openai([message])
    assert output == [{"role": "tool", "tool_call_id": "x", "content": "NEW"}]


def test_silent_mcp_timeout_closes_process() -> None:
    client = StdioMCPClient((sys.executable, "-c", "import time; time.sleep(30)"), {}, 0.05)
    with pytest.raises(TimeoutError):
        client.list_tools()
    assert client.process.poll() is not None
    assert not client._stderr_thread.is_alive()
    assert client.process.stdin is not None and client.process.stdin.closed
    assert client.process.stdout is not None and client.process.stdout.closed
    assert client.process.stderr is not None and client.process.stderr.closed


def test_expired_lease_reclaimed_and_stale_save_rejected(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    task = store.create("lease")
    claimed = store.claim(task.id, "old", lease_seconds=-1)
    assert claimed is not None
    # Reclaim requires evidence that the prior execution has stopped; wall-clock
    # lease expiry alone is not sufficient for an in-process runner.
    claimed.execution_active = False
    store.save(claimed)
    reclaimed = store.claim(task.id, "new")
    assert reclaimed is not None and reclaimed.owner == "new"
    stale = store.get(task.id)
    current = store.get(task.id)
    current.result = "winner"
    store.save(current)
    with pytest.raises(VersionConflict):
        store.save(stale)


def test_worker_enforces_structured_write_effect_and_releases_lease(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    task = store.create("edit", "modify config", effects=frozenset({"write"}))
    worker = AutonomousWorker("w", store, lambda task, scope: "must not run")
    worker.start()
    assert worker.step() == "worktree_required"
    saved = store.get(task.id)
    assert saved.status == "blocked" and saved.lease_until is None


def test_nested_depth_is_parent_derived(tmp_path: Path) -> None:
    supervisor = AgentSupervisor(max_depth=1)
    parent = ExecutionScope("s", "p", tmp_path, frozenset({"read"}), 3, 3, depth=1)
    with pytest.raises(ValueError, match="depth"):
        supervisor.spawn(parent, AgentSpec("nested", frozenset({"read"})),
                         lambda scope, prompt: AgentResult("ok", prompt))
    supervisor.close()


def test_factory_exposes_enabled_services(tmp_path: Path) -> None:
    features = FeatureSet(agents=True, skills=True, scheduler=True, mcp=True, worktrees=True,
                          teams=True, autonomy=True)
    harness = HarnessFactory().build(tmp_path, features)
    health = harness.health()
    assert all(health[name] == "enabled" for name in vars(features))
    assert health["executions"]["cooperative_execution"] == "implemented"
    assert harness.get("scheduler") is not None


def test_cron_sunday_and_trust_close() -> None:
    from datetime import UTC, datetime
    sunday = datetime(2026, 7, 5, 0, 0, tzinfo=UTC)
    assert cron_matches("0 0 * * 0", sunday)
    assert cron_matches("0 0 * * 7", sunday)
    rendered = render_sections([ContextSection("x", 1, TrustLevel.TRUSTED, 10, "ok")])
    assert "</trusted:x>" in rendered


def test_docker_background_cancel_stops_container(tmp_path: Path) -> None:
    class SlowClient:
        def __init__(self) -> None:
            self.stopped = threading.Event()

        def run(self, args: list[str], timeout: int | None = None) -> ProcessResult:
            if args[:1] == ["run"]:
                return ProcessResult(0, "id", "")
            if args[:1] == ["exec"]:
                self.stopped.wait(5)
                return ProcessResult(0, "", "")
            if args[:1] == ["version"]:
                return ProcessResult(0, "", "")
            self.stopped.set()
            return ProcessResult(0, "", "")

    client = SlowClient()
    env = DockerEnvironment(tmp_path, SandboxConfig(mode="docker"), client=client,
                            container_name="cancel-test")
    cancellation = threading.Event()
    result_box: list[ProcessResult] = []
    thread = threading.Thread(target=lambda: result_box.append(
        env.run_process_cancellable("sleep 30", 30, cancellation)))
    thread.start()
    time.sleep(0.05)
    cancellation.set()
    thread.join(2)
    assert not thread.is_alive()
    assert result_box[0].exit_code == 130
