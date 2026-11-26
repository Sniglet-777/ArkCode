"""Demonstrate the file repair and permission denial integration scenarios offline."""

from __future__ import annotations

import json
import os
from difflib import unified_diff
from pathlib import Path
from tempfile import TemporaryDirectory

from code_agent_harness.cli import build_loop, build_services
from code_agent_harness.hooks.payloads import HookType
from code_agent_harness.llm.base import LLMResponse, ToolCall
from code_agent_harness.llm.fake_client import FakeLLMClient


def main() -> None:
    # Use the built-in settings with a fresh workspace, even on configured machines.
    for name in list(os.environ):
        if name.startswith("HARNESS_"):
            del os.environ[name]

    print("Code Agent Harness offline demo (scripted FakeLLMClient responses)")
    with TemporaryDirectory(prefix="code-agent-harness-demo-") as temporary:
        workspace = Path(temporary)
        filename = "calculator.py"
        source = workspace / filename
        before = "def add(a, b):\n    return a - b\n"
        source.write_text(before, encoding="utf-8")

        services = build_services(workspace)
        llm = services.llm
        if not isinstance(llm, FakeLLMClient):
            raise RuntimeError("The offline demo requires FakeLLMClient.")
        llm.responses.clear()
        llm.responses.extend([
            LLMResponse(tool_calls=[ToolCall("read", "read_file", {"path": filename})]),
            LLMResponse(tool_calls=[ToolCall("edit", "edit_file", {
                "path": filename,
                "old_text": "return a - b",
                "new_text": "return a + b",
            })]),
            LLMResponse(text="Fixed add() in calculator.py."),
            LLMResponse(tool_calls=[ToolCall("write", "write_file", {
                "path": ".env",
                "content": "DEMO_FLAG=1\n",
            })]),
            LLMResponse(text="The workspace policy denied writing .env."),
        ])

        loop = build_loop(services=services)
        try:
            repair = loop.run_turn("Fix add() in calculator.py.")
            after = source.read_text(encoding="utf-8")
            if not repair.stopped or after != before.replace("a - b", "a + b"):
                raise SystemExit("Demo failed: calculator.py was not repaired as expected.")

            print("\nFile diff:")
            print("".join(unified_diff(
                before.splitlines(keepends=True), after.splitlines(keepends=True),
                fromfile=f"a/{filename}", tofile=f"b/{filename}",
            )), end="")

            denial = loop.run_turn("Write a demo flag to .env.")
            events = loop.transcript.read_events()
            successful_tools = [
                event.payload["tool"] for event in events
                if event.type == "tool_result" and event.payload["ok"]
            ]
            if successful_tools != ["read_file", "edit_file"]:
                raise SystemExit("Demo failed: the file tools did not complete as expected.")
            decisions = [
                event.payload for event in events if event.type == "permission_decision"
            ]
            expected = [("read_file", "allow"), ("edit_file", "allow"), ("write_file", "deny")]
            if [(event["tool"], event["decision"]) for event in decisions] != expected:
                raise SystemExit("Demo failed: the recorded permission decisions were unexpected.")
            if not denial.stopped or (workspace / ".env").exists():
                raise SystemExit("Demo failed: the protected file write was not blocked.")

            print("\nPermission decisions from the JSONL transcript:")
            for event in decisions:
                print(json.dumps({
                    "type": "permission_decision",
                    "tool": event["tool"],
                    "decision": event["decision"],
                }))
            print("PASS: calculator.py repaired, .env not created.")
        finally:
            loop.hooks.run(HookType.SESSION_END, "*", {"session_id": loop.session.id})
            services.background.close()
            services.executions.close()


if __name__ == "__main__":
    main()
