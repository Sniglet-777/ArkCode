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
import re
import tempfile
from pathlib import Path
from typing import Any

OPENAI_MODEL = "gpt-5.6-sol"
ANTHROPIC_MODEL = "claude-opus-5"
FIXTURE_NAME = "agent_e2e_fixture.txt"
SECRET = "ORBIT-7319"


def _load_config_values(config_file: Path | None) -> dict[str, str]:
    """Read either dotenv assignments or quoted JSON-like config fragments."""
    if config_file is None or not config_file.exists():
        return {}
    values: dict[str, str] = {}
    for raw in config_file.read_text(encoding="utf-8").splitlines():
        dotenv = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$", raw)
        quoted = re.match(r'^\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*:\s*"(.*)"\s*,?\s*$', raw)
        match = dotenv or quoted
        if match:
            values[match.group(1)] = match.group(2).strip().strip('"\'')
    return values


def _configure_env(
    provider: str, base_url: str, credential: str, model: str, workspace: Path
) -> None:
    settings = {
        "HARNESS_PROVIDER": provider,
            "HARNESS_MODEL": model,
            "HARNESS_BASE_URL": base_url.rstrip("/"),
            "HARNESS_WORKSPACE": str(workspace),
            "HARNESS_MAX_TURNS": "6",
            "HARNESS_SANDBOX": "local",
    }
    settings["ANTHROPIC_AUTH_TOKEN" if provider == "anthropic" else "OPENAI_API_KEY"] = credential
    os.environ.update(settings)


def _event_summary(loop: Any) -> list[dict[str, Any]]:
    return [
        {"type": event.type, "payload": event.payload}
        for event in loop.transcript.read_events()
        if event.type in {"user_input", "assistant_response", "tool_call"}
    ]


def run(provider: str, base_url: str, credential: str, model: str) -> dict[str, Any]:
    # Imports occur after environment setup so the normal factory path is used.
    from code_agent_harness.cli import build_loop

    with tempfile.TemporaryDirectory(prefix="cah-real-e2e-") as temporary:
        workspace = Path(temporary)
        (workspace / FIXTURE_NAME).write_text(
            f"The verification code is {SECRET}.\n", encoding="utf-8"
        )
        _configure_env(provider, base_url, credential, model, workspace)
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
        "provider": provider,
        "model": model,
        "base_url": base_url,
        "assertions": {
            "schema_selected_read_file": bool(read_calls),
            "read_file_parameter_is_correct": bool(read_calls),
            "loop_continued_after_tool_result": len(assistant_responses) >= 3,
            "first_turn_final_answer": SECRET in first.text,
            "same_session_follow_up": SECRET in second.text,
        },
        "first_turn": {"text": first.text, "turns": first.turns, "stopped": first.stopped},
        "follow_up": {"text": second.text, "turns": second.turns, "stopped": second.stopped},
        "trace": events,
    }
    if not all(result["assertions"].values()):
        raise AssertionError(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("openai", "anthropic"), default="openai")
    parser.add_argument(
        "--base-url", help="Provider-compatible API base URL; defaults to environment/config."
    )
    parser.add_argument("--model")
    parser.add_argument(
        "--config-file", type=Path, help="Optional dotenv or quoted JSON-like config fragment."
    )
    parser.add_argument("--output", type=Path, help="Write the redacted JSON proof to this path.")
    args = parser.parse_args()
    config = _load_config_values(args.config_file)
    if args.provider == "anthropic":
        credential = os.getenv("ANTHROPIC_AUTH_TOKEN") or config.get("ANTHROPIC_AUTH_TOKEN", "")
        base_url = (
            args.base_url
            or os.getenv("ANTHROPIC_BASE_URL")
            or config.get("ANTHROPIC_BASE_URL", "")
        )
        model = args.model or ANTHROPIC_MODEL
        if not credential or not base_url:
            raise SystemExit(
                "Set ANTHROPIC_AUTH_TOKEN and ANTHROPIC_BASE_URL before running this check."
            )
    else:
        credential = os.getenv("AGENTROUTER_API_KEY") or os.getenv("OPENAI_API_KEY", "")
        base_url = args.base_url or os.getenv("AGENTROUTER_BASE_URL", "https://agentrouter.org/v1")
        model = args.model or OPENAI_MODEL
        if not credential:
            raise SystemExit(
                "Set AGENTROUTER_API_KEY (or OPENAI_API_KEY) before running this check."
            )

    result = run(args.provider, base_url, credential, model)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
