# Full20 Review Resolution

Status: R5-R8 implemented and locally verified in `feat/full-20-harness`; `main` was not merged.

| Review issue | Root cause | Fix files | Regression test | Commit | Status |
|---|---|---|---|---|---|
| Scope could dispatch unauthorized effects | Loop forwarded calls without effect check | `runtime/loop.py`, `tools/dispatcher.py` | execution-scope boundary suite | R5 | FIXED |
| Scope turn budget ignored | Loop used only its own limit | `runtime/loop.py` | cumulative multi-turn scope tests | R5 | FIXED |
| Child depth spoofable | Spawn trusted `AgentSpec.depth` | `runtime/execution_scope.py`, `agents/supervisor.py` | `test_nested_depth_is_parent_derived` | R1 | FIXED |
| Write isolation inferred from description | Worker scanned free text | `tasks/models.py`, `tasks/store.py`, `agents/worker.py` | explicit effect and legacy wording tests | R8 | FIXED |
| Team fake worktree accepted | Coordinator checked only non-empty ID | `teams/coordinator.py` | shared Factory worktree rejection test | R6 | FIXED |
| Stale task writes lost | Save incremented without CAS | `tasks/store.py` | stale save and worktree CAS failure tests | R7 | FIXED |
| Expired claims stranded | Claim required pending and no owner | `tasks/store.py`, `agents/worker.py` | expired worker reclaim test | R7 | FIXED |
| Worktree/task binding diverged | Create wrote only worktree record | `environment/worktree.py`, `persistence/worktree_store.py` | real Git compensation and binding tests | R7 | FIXED |
| Worker leaked claims on failure/cancel/timeout | Runner was synchronous and unhandled | `agents/worker.py` | terminal-state and retained-lease tests | R7 | FIXED |
| Worker runner unbounded | No deadline join or cancellation observation | `agents/worker.py` | cooperative timeout and explicit not-stopped contract | R7 | FIXED |
| Docker cancellation did not stop execution | Runner blocked without monitor | `environment/docker.py` | fake-client cancellation test only | R3 | CANNOT VERIFY |
| Running subagent cancellation was ineffective | Only `Future.cancel()` was used | `agents/supervisor.py` | parent propagation and bounded close tests | R7 | FIXED |
| MCP timeout hung in executor shutdown | Context manager waited for blocked reader | `mcp/transports/stdio.py` | process, pipe and drainer assertions | R8 | FIXED |
| MCP stderr could deadlock stdout | stderr pipe was never drained | `mcp/transports/stdio.py` | stdio transport coverage | R8 | FIXED |
| Hook timeout left descendants alive | Direct subprocess timeout lacked process group | `hooks/subprocess_executor.py` | hook timeout coverage | R3 | FIXED |
| OpenAI resent compacted blocks | Adapter serialized stale `message.blocks` | `llm/openai_client.py` | `test_openai_uses_compacted_legacy_blocks` | R4 | FIXED |
| Factory only reported feature flags | Feature services were not constructed | `runtime/factory.py` | shared identity and end-to-end service tests | R6 | FIXED |
| MCP publication was non-transactional | Registry mutated before discovery completed | `mcp/manager.py` | failure rollback and successful replacement tests | R8 | FIXED |
| Cron weekday was Python-native | Monday=0 was passed to cron | `scheduler/parser.py` | alias/list/range/step and DOM/DOW tests | R8 | FIXED |
| Trust closing tags were malformed | Closing tag omitted trust qualifier | `context/sources.py` | paired labels and injection rejection tests | R8 | FIXED |
| Cooperative timeout released/reclaimed ambiguously | Thread timeout had no persisted execution-liveness contract | `agents/worker.py`, `tasks/models.py`, `tasks/store.py` | uncooperative/cooperative lifecycle and restart tests | cancellation closure | FIXED |
| Side-effecting deadline could use in-process callback | Runner capability was implicit | `agents/worker.py` | structured effects reject cooperative and accept fake hard runner | cancellation closure | FIXED |

## Second independent review (R5-R8)

| Review issue | Resolution evidence | Status |
|---|---|---|
| H1 mandatory scope and cumulative budgets | Dispatcher requires scope, root scope is explicit, effects fail closed, counters live on scope, blocking calls use the bounded execution adapter | PARTIALLY FIXED |
| H2 shared Factory dependency graph | `HarnessServices` owns the single registry/store graph; MCP, worktree, team and worker identity and end-to-end tests use those instances | FIXED |
| H3 worker and subagent lifecycle | cooperative task scopes, retained lease for non-stopping runners, terminal failure states, expired reclaim, parent cancellation, active-handle cleanup and bounded close | FIXED |
| H4 transactional worktree lifecycle | real-Git failure injection covers record and Task CAS failures; remove/missing reconciliation clears Task bindings; failed cleanup records an orphan when persistence remains available | FIXED |
| M1 subagent cancellation and cleanup | parent-linked tokens, active-only limit, completed result archive and bounded close with explicit false result for non-cooperative runners | FIXED |
| M2 structured task effects | description inference removed; API accepts validated effects; missing legacy effects load as an empty read-only set | FIXED |
| M3 MCP publication and stdio ownership | manager lock, public snapshots/replacement, rollback/replacement tests, process-group termination, pipe close and bounded drainer join | FIXED |
| M4 cron and context hardening | Sunday aliases across list/range/step, DOM/DOW OR semantics, invalid expressions, and hostile section-name tests | FIXED |

`H1` now has an explicit boundary rather than an implied hard-stop guarantee.
Python cannot forcibly terminate a non-cooperative thread: its task remains
`cancelling`/`stuck`, owned, leased, and visible in worker health until observed
exit. Work requiring hard cancellation must use a process, subprocess, or
container runner. The dispatcher rejects new effects after scope cancellation.

## Verification boundary

Local unit, integration, ruff, and mypy checks pass. Docker tests using a real
daemon and tests against a real external MCP server were not run in this
environment. Local subprocess MCP tests cover publication rollback, successful
replacement, protocol calls, timeout cleanup, process exit, pipe closure and
stderr-drainer termination. Real Docker and external MCP behavior remains
`CANNOT VERIFY` on this host.

## Third independent review - confirmed High findings

| Finding | Resolution evidence | Status |
|---|---|---|
| H-2 public task status bypass | `task_update` is metadata-only; claim creates execution id; one explicit TaskStore transition table checks owner, execution id and current status under lock | FIXED |
| H-3 anonymous daemon bounded calls | shared Factory execution manager retains non-daemon LLM/tool handles, limits active calls, reports health/close, and discards late results | FIXED |

Cooperative cancellation is implemented and accurately reports operations that
have not exited. It is not hard cancellation. Process, subprocess, and container
hard-runner lifecycles are contract-only with adapters unavailable. A tool that
explicitly requires hard deadline semantics fails closed before invocation.
The final generic-invariance blocker was resolved at the heterogeneous registry
boundary without covariance, ignores, or public API type erasure; all pytest,
ruff, mypy, and diff gates pass.
