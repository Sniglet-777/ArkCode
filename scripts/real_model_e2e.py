#!/usr/bin/env python3
"""Run a credentialed, OpenAI-compatible AgentLoop acceptance check.

This is deliberately a script rather than a pytest test: it sends paid network
requests and needs a real model.  It asserts the exact interview behaviours:
schema-guided tool choice and arguments, a tool-result loop, a final answer,
and a follow-up in the same in-memory session.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any

MODEL = "gpt-5.6-sol"
FIXTURE_NAME = "agent_e2e_fixture.txt"
SECRET = "ORBIT-7319"


def _configure_env(base_url: str, api_key: str, model: str, workspace: Path) -> None:
    os.environ.update(
        {
            "HARNESS_PROVIDER": "openai",
            "HARNESS_MODEL": model,
            "HARNESS_BASE_URL": base_url.rstrip("/"),
            "HARNESS_WORKSPACE": str(workspace),
            "HARNESS_MAX_TURNS": "6",
            "HARNESS_SANDBOX": "local",
            "OPENAI_API_KEY": api_key,
        }
    )


def _event_summary(loop: Any) -> list[dict[str, Any]]:
    return [
        {"type": event.type, "payload": event.payload}
        for event in loop.transcript.read_events()
        if event.type in {"user_input", "assistant_response", "tool_call"}
    ]


def run(base_url: str, api_key: str, model: str) -> dict[str, Any]:
    # Imports occur after environment setup so the normal factory path is used.
    from code_agent_harness.cli import build_loop

    with tempfile.TemporaryDirectory(prefix="cah-real-e2e-") as temporary:
        workspace = Path(temporary)
        (workspace / FIXTURE_NAME).write_text(
            f"The verification code is {SECRET}.\n", encoding="utf-8"
        )
        _configure_env(base_url, api_key, model, workspace)
        loop = build_loop(workspace)

        first = loop.run_turn(
            f"Read {FIXTURE_NAME} with the read_file tool. Do not guess its contents; "
            "after receiving the tool result, reply with the verification code only."
        )
        second = loop.run_turn(
            "In this same session, what verification code did the file contain? "
            "Answer from the prior tool result without calling a tool."
        )
        events = _event_summary(loop)

    tool_calls = [entry for entry in events if entry["type"] == "tool_call"]
    read_calls = [
        entry
        for entry in tool_calls
        if entry["payload"].get("tool") == "read_file"
        and entry["payload"].get("input", {}).get("path") == FIXTURE_NAME
    ]
    assistant_responses = [entry for entry in events if entry["type"] == "assistant_response"]
    result = {
        "model": model,
        "base_url": base_url,
        "assertions": {
            "schema_selected_read_file": bool(read_calls),
            "read_file_parameter_is_correct": bool(read_calls),
            "loop_continued_after_tool_result": len(assistant_responses) >= 3,
            "first_turn_final_answer": SECRET in first.text,
            "same_session_follow_up": SECRET in second.text,
        },
        "first_turn": {"text": first.text, "turns": first.turns, "completed": first.completed},
        "follow_up": {"text": second.text, "turns": second.turns, "completed": second.completed},
        "trace": events,
    }
    if not all(result["assertions"].values()):
        raise AssertionError(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url", default=os.getenv("AGENTROUTER_BASE_URL", "https://agentrouter.org/v1")
    )
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--output", type=Path, help="Write the redacted JSON proof to this path.")
    args = parser.parse_args()
    api_key = os.getenv("AGENTROUTER_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("Set AGENTROUTER_API_KEY (or OPENAI_API_KEY) before running this check.")

    result = run(args.base_url, api_key, args.model)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
