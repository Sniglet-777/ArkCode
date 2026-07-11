from __future__ import annotations

import time
from pathlib import Path

from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.permissions.approval import (
    ApprovalRequest,
    ApprovalResponse,
    DenyApprovalBroker,
    response_allows,
)
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.persistence.artifact_store import ArtifactStore
from code_agent_harness.persistence.transcript import TranscriptStore
from code_agent_harness.tools.base import ToolContext
from code_agent_harness.tools.builtin import register_builtin_tools
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def test_approval_response_cannot_replay_for_other_input() -> None:
    first = ApprovalRequest.create("run_shell", {"command": "echo one"}, "ask", "medium")
    second = ApprovalRequest.create("run_shell", {"command": "echo two"}, "ask", "medium")
    response = ApprovalResponse(first.id, first.scope_digest, True)

    assert response_allows(first, response)
    assert not response_allows(second, response)


def test_expired_approval_is_rejected() -> None:
    request = ApprovalRequest.create(
        "run_shell", {"command": "echo one"}, "ask", "medium", ttl_seconds=-1
    )
    response = ApprovalResponse(request.id, request.scope_digest, True)

    assert time.monotonic() >= request.expires_at
    assert not response_allows(request, response)


def test_noninteractive_deny_has_no_shell_side_effect(tmp_path: Path) -> None:
    registry = ToolRegistry()
    registry.register_many(register_builtin_tools())
    dispatcher = ToolDispatcher(
        registry,
        ToolContext(LocalEnvironment(tmp_path)),
        PolicyEngine(tmp_path, default_shell="ask"),
        HookManager(),
        approval_broker=DenyApprovalBroker(),
    )

    from code_agent_harness.runtime.execution_scope import ExecutionScope
    scope = ExecutionScope("s", "a", tmp_path, frozenset({"process"}), 10, 10)
    result = dispatcher.dispatch("run_shell", {"command": "touch denied.txt"}, scope)

    assert not result.ok
    assert not (tmp_path / "denied.txt").exists()


def test_transcript_redacts_nested_secrets(tmp_path: Path) -> None:
    transcript = TranscriptStore(tmp_path, "s")
    transcript.append(
        "tool_result",
        {"authorization": "Bearer actual", "nested": {"api_key": "sk-secretvalue123456"}},
    )

    persisted = transcript.path.read_text(encoding="utf-8")

    assert "actual" not in persisted
    assert "secretvalue" not in persisted
    assert persisted.count("[REDACTED]") == 2


def test_artifact_redacts_key_material(tmp_path: Path) -> None:
    path = ArtifactStore(tmp_path).write_text(
        "test", "API_KEY=sk-abcdefghijklmnopqrstuv"
    )

    persisted = path.read_text(encoding="utf-8")

    assert "abcdefghijkl" not in persisted
    assert "[REDACTED]" in persisted


def test_symlink_escape_remains_denied(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-security-target"
    outside.mkdir(exist_ok=True)
    link = tmp_path / "link"
    link.symlink_to(outside, target_is_directory=True)

    decision = PolicyEngine(tmp_path).check_tool("write_file", {"path": "link/file"})

    assert decision.decision.value == "deny"
