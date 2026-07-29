# Real Model Verification

> Executed: 2026-07-29
> Provider: Anthropic-compatible gateway at `https://agentrouter.org`
> Model: `claude-opus-5`

The credentialed acceptance script `scripts/real_model_e2e.py` completed successfully.
Its full local, redacted trace is written to the ignored path
`runs/claude-opus-5-e2e.json`; no credential is included in that file or this report.

| Required behaviour | Observed result |
|---|---|
| Select a tool from its JSON Schema | Selected `read_file` |
| Generate correct tool parameters | `{"path": "agent_e2e_fixture.txt"}` |
| Continue after a tool result | First turn used two model calls |
| Return a final answer | Returned the fixture verification value |
| Follow up in the same session | Recalled the value without another tool call |

The first turn stopped after two runtime turns. The follow-up stopped after one
runtime turn, using the existing `AgentSession` history.
