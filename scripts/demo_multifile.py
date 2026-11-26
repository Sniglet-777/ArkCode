"""Run the offline multi-file repair case with a fixed regression suite."""

from __future__ import annotations

import json
import os
from contextlib import redirect_stdout
from difflib import unified_diff
from io import StringIO
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from code_agent_harness.cli import build_loop, build_services
from code_agent_harness.hooks.payloads import HookType
from code_agent_harness.llm.base import LLMResponse, ToolCall
from code_agent_harness.llm.fake_client import FakeLLMClient
from code_agent_harness.permissions.approval import ApprovalRequest, ApprovalResponse
from code_agent_harness.persistence.transcript import TranscriptEvent
from code_agent_harness.runtime.models import StopReason

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "multifile-fix"
TEST_FILE = "tests/test_job_plan.py"
TEST_INPUT = {"command": "python -B -m unittest discover -s tests -v", "timeout": 20}
EDITS = {
    "job_options.py": (
        "    return DEFAULT_TIMEOUT_SECONDS",
        '    return project_config.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)',
    ),
    "job_plan.py": (
        "resolve_timeout(project_config)",
        "resolve_timeout(project_config, cli_timeout)",
    ),
}


class TestCommandApproval:
    """Approve only the fixed regression command in the temporary workspace."""

    def request(self, request: ApprovalRequest) -> ApprovalResponse:
        approved = request.tool == "run_shell" and request.tool_input == TEST_INPUT
        return ApprovalResponse(request.id, request.scope_digest, approved)


def scripted_responses() -> list[LLMResponse]:
    return [
        LLMResponse(tool_calls=[ToolCall("test-before", "run_shell", TEST_INPUT)]),
        LLMResponse(text="Baseline test run complete."),
        LLMResponse(tool_calls=[
            ToolCall(f"read-{path}", "read_file", {"path": path})
            for path in (*EDITS, TEST_FILE)
        ]),
        LLMResponse(tool_calls=[
            ToolCall(f"edit-{path}", "edit_file", {
                "path": path, "old_text": old_text, "new_text": new_text,
            })
            for path, (old_text, new_text) in EDITS.items()
        ]),
        LLMResponse(tool_calls=[ToolCall("test-after", "run_shell", TEST_INPUT)]),
        LLMResponse(text="Scripted repair and test run complete."),
    ]


def test_output(events: list[TranscriptEvent], exit_code: int, summary: str) -> str:
    results = [
        event.payload for event in events
        if event.type == "tool_result" and event.payload["tool"] == "run_shell"
    ]
    if len(results) != 1:
        raise SystemExit("Case failed: expected exactly one recorded test run in this phase.")
    payload = results[0]
    output = str(payload["content"])
    if (
        payload["metadata"].get("exit_code") != exit_code
        or "Ran 3 tests" not in output
        or not output.endswith(summary)
    ):
        raise SystemExit(f"Case failed: unexpected test result.\n{output}")
    return output


def print_trace(events: list[TranscriptEvent]) -> None:
    """Export only the fields needed to inspect the case. No raw tool payloads."""
    print("\nRedacted JSONL trace:")
    for event in events:
        if event.type not in {"tool_call", "permission_decision", "tool_result"}:
            continue
        payload = event.payload
        row: dict[str, object] = {"type": event.type, "tool": payload["tool"]}
        if event.type == "tool_call":
            path = payload["input"].get("path")
            if path in (*EDITS, TEST_FILE):
                row["path"] = path
        elif event.type == "permission_decision":
            row["decision"] = payload["decision"]
        else:
            row["ok"] = payload["ok"]
            if payload["tool"] == "run_shell":
                row["exit_code"] = payload["metadata"]["exit_code"]
        print(json.dumps(row))


def main() -> None:
    # Ignore local model and workspace settings, as in the quick demo.
    for name in list(os.environ):
        if name.startswith("HARNESS_"):
            del os.environ[name]

    with TemporaryDirectory(prefix="code-agent-harness-case-") as temporary:
        workspace = Path(temporary) / "workspace"
        copytree(FIXTURE, workspace)
        before = {path: (workspace / path).read_text(encoding="utf-8") for path in EDITS}
        test_source = (workspace / TEST_FILE).read_bytes()

        services = build_services(workspace)
        llm = services.llm
        if not isinstance(llm, FakeLLMClient):
            raise RuntimeError("The offline case requires FakeLLMClient.")
        llm.responses.clear()
        llm.responses.extend(scripted_responses())
        services.dispatcher.approval_broker = TestCommandApproval()

        loop = build_loop(services=services)
        try:
            # The report below uses persisted tool results instead of hook previews.
            with redirect_stdout(StringIO()):
                baseline = loop.run_turn("Run the regression tests before making changes.")
                baseline_events = loop.transcript.read_events()
                before_tests = test_output(baseline_events, 1, "FAILED (failures=2)")
                repair = loop.run_turn("Fix timeout precedence in both modules and rerun the tests.")
            events = loop.transcript.read_events()
            after_tests = test_output(events[len(baseline_events):], 0, "OK")
            if any(
                not result.stopped or result.reason != StopReason.COMPLETED
                for result in (baseline, repair)
            ):
                raise SystemExit("Case failed: a scripted turn did not complete.")
            if (workspace / TEST_FILE).read_bytes() != test_source:
                raise SystemExit("Case failed: the regression tests were modified.")

            diff = []
            for path, (old_text, new_text) in EDITS.items():
                repaired = (workspace / path).read_text(encoding="utf-8")
                if old_text not in before[path]:
                    raise SystemExit(f"Case failed: missing original bug in {path}.")
                if repaired != before[path].replace(old_text, new_text, 1):
                    raise SystemExit(f"Case failed: unexpected edit in {path}.")
                diff.extend(unified_diff(
                    before[path].splitlines(keepends=True), repaired.splitlines(keepends=True),
                    fromfile=f"a/{path}", tofile=f"b/{path}", n=1,
                ))

            print("Code Agent Harness multi-file repair (scripted FakeLLMClient responses)")
            print(f"Test command (both runs): {TEST_INPUT['command']}")
            for phase, output in (
                ("Before repair (exit 1)", before_tests),
                ("After repair (exit 0)", after_tests),
            ):
                print(f"\n{phase}:")
                for line in output.splitlines():
                    if line.startswith(("test_", "Ran ", "FAILED", "OK")):
                        print(line)
            print("\nFile diff:")
            print("".join(diff), end="")
            print_trace(events)
            print("PASS: both source files repaired; the regression suite was unchanged.")
        finally:
            loop.hooks.run(HookType.SESSION_END, "*", {"session_id": loop.session.id})
            services.background.close()
            services.executions.close()


if __name__ == "__main__":
    main()
