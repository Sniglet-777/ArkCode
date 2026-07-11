# Full20 Final Capability Matrix

| Capability | Formal implementation | Acceptance evidence | Status |
|---|---|---|---|
| s01 Agent Loop | typed blocks, scope, budgets, tracked cooperative LLM calls | loop/adapter/bounded suites | cooperative implemented |
| s02 Tool Use | schema validation, effect metadata, dispatcher | tool/Phase4 tests | implemented |
| s03 Permission | path/shell policy and scoped approval | security suites | implemented |
| s04 Hooks | six lifecycle events and subprocess executor | hooks/CLI tests | implemented |
| s05 TodoWrite | agent-scoped durable TodoStore and prompt | Phase4 tests | implemented |
| s06 Subagent | bounded supervisor and reduced child scope | subagent integration | implemented |
| s07 Skill Loading | trusted catalog and key-only load | skill security tests | implemented |
| s08 Context Compact | layered compact and pair invariant | compaction suites | implemented |
| s09 Memory | pending/approve scoped catalog | Phase4 memory tests | implemented |
| s10 System Prompt | bounded trusted/untrusted sections | context suites | implemented |
| s11 Error Recovery | bounded retry and actual fallback request | recovery tests | implemented |
| s12 Task System | durable version/lease/CAS claim | task race tests | implemented |
| s13 Background | durable state/cancel/reconcile | background tests | implemented |
| s14 Cron | parser/FakeClock/idempotent triggers | restart test | implemented |
| s15 Agent Teams | identity, worktree gate, durable mailbox | mailbox/isolation | implemented |
| s16 Team Protocols | scoped durable idempotent state | protocol tests | implemented |
| s17 Autonomous cooperative | finite step, budgets, pause/cancel/claim, execution-id CAS | autonomy/task tests | implemented |
| s17 process hard runner | terminate/kill/wait protocol | fake handle state-machine test | contract-only; adapter unavailable |
| s17 subprocess hard runner | terminate/kill/wait protocol | fake handle state-machine test | contract-only; adapter unavailable |
| s17 container hard runner | terminate/kill/wait protocol | fake handle state-machine test | contract-only; adapter unavailable |
| s18 Worktree | argv Git, registry, dirty keep/reconcile | real Git lifecycle | implemented |
| s19 MCP | stdio initialize/discover/call/disconnect/policy | stdio integration | implemented |
| s20 Harness | feature-gated factory, shared execution registry and accurate adapter health | factory/final matrix | cooperative implemented; hard adapters unavailable |

“Cooperative implemented” does not mean a Python thread can be forcibly stopped.
The registry retains and reports calls until observed exit. Docker isolation is
separate from the autonomous hard-runner contract and was not live-validated on
this host because the current user cannot access the Docker socket.
