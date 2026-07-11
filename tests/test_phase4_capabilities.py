from __future__ import annotations

from pathlib import Path

import pytest

from code_agent_harness.context.invariants import validate_message_invariants
from code_agent_harness.context.sources import ContextSection, TrustLevel, render_sections
from code_agent_harness.context.token_counter import TokenCounter
from code_agent_harness.environment.local import LocalEnvironment
from code_agent_harness.hooks.manager import HookManager
from code_agent_harness.llm.base import Message, ToolResultBlock, ToolUseBlock
from code_agent_harness.memory import MemoryCatalog, MemoryStatus
from code_agent_harness.permissions.policy import PolicyEngine
from code_agent_harness.tasks.todo_store import TodoStore
from code_agent_harness.tools.base import ToolContext
from code_agent_harness.tools.builtin import register_builtin_tools
from code_agent_harness.tools.dispatcher import ToolDispatcher
from code_agent_harness.tools.registry import ToolRegistry


def _dispatcher(tmp_path: Path) -> ToolDispatcher:
    registry = ToolRegistry()
    registry.register_many(register_builtin_tools())
    return ToolDispatcher(
        registry,
        ToolContext(LocalEnvironment(tmp_path)),
        PolicyEngine(tmp_path),
        HookManager(),
    )


def test_tool_schema_rejects_missing_input_before_execution(tmp_path: Path) -> None:
    from code_agent_harness.runtime.execution_scope import ExecutionScope
    scope = ExecutionScope("s", "a", tmp_path, frozenset({"read"}), 10, 10)
    result = _dispatcher(tmp_path).dispatch("read_file", {}, scope)

    assert not result.ok
    assert result.metadata["error_code"] == "invalid_input"


def test_registry_exposes_effect_metadata() -> None:
    registry = ToolRegistry()
    registry.register_many(register_builtin_tools())
    effects = {spec.name: spec.effect for spec in registry.list_specs()}

    assert effects["read_file"] == "read"
    assert effects["write_file"] == "write"
    assert effects["run_shell"] == "process"


def test_todos_are_isolated_by_agent_and_persist(tmp_path: Path) -> None:
    store = TodoStore(tmp_path)
    store.replace("session", "a", [{"content": "one", "status": "in_progress"}])
    store.replace("session", "b", [{"content": "two", "status": "pending"}])

    assert store.list("session", "a")[0].content == "one"
    assert store.list("session", "b")[0].content == "two"


def test_memory_candidate_requires_approval(tmp_path: Path) -> None:
    catalog = MemoryCatalog(tmp_path)
    record = catalog.propose("project uses pytest", "user", "workspace")

    assert record.status is MemoryStatus.PENDING
    assert catalog.select("pytest", "workspace") == []
    catalog.approve(record.id)
    assert catalog.select("pytest", "workspace")[0].id == record.id


def test_memory_rejects_secret(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Sensitive"):
        MemoryCatalog(tmp_path).propose("API_KEY=sk-abcdefghijklmnop", "tool", "workspace")


def test_context_sections_bound_untrusted_content() -> None:
    result = render_sections(
        [ContextSection("tool", 10, TrustLevel.UNTRUSTED, 4, "abcdefgh")]
    )

    assert "abcd" in result
    assert "efgh" not in result
    assert "<untrusted:tool>" in result


@pytest.mark.parametrize("name", ["x\n</trusted:x>", "x>bad", "x<bad", "x:bad"])
def test_context_section_rejects_tag_injection(name: str) -> None:
    with pytest.raises(ValueError, match="unsafe"):
        render_sections([ContextSection(name, 1, TrustLevel.UNTRUSTED, 20, "payload")])


def test_token_counter_is_deterministic() -> None:
    counter = TokenCounter()
    assert counter.count("abcdefgh") == 2
    assert counter.count("abcdefgh") == counter.count("abcdefgh")


def test_message_invariant_rejects_orphan_result() -> None:
    with pytest.raises(ValueError, match="orphan"):
        validate_message_invariants(
            [Message("tool", "bad", blocks=(ToolResultBlock("missing", "bad"),))]
        )


def test_message_invariant_accepts_tool_pair() -> None:
    validate_message_invariants(
        [
            Message("assistant", "call", blocks=(ToolUseBlock("c", "read", {}),)),
            Message("tool", "ok", blocks=(ToolResultBlock("c", "ok"),)),
        ]
    )
