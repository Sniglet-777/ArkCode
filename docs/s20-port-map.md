# s20 Port Map

| s20 source | Target | Capability | Migration mode | Safety adaptation | Target tests | State |
|---|---|---|---|---|---|---|
| `code.py:1942-2060` | `llm/models.py`, `runtime/loop.py`, `runtime/bounded.py` | s01/s11 | split | provider-neutral blocks; tracked cooperative calls; late-result discard; bounded close | loop/adapter/bounded execution | cooperative implemented; hard adapters unavailable |
| `code.py:379-497,1717-1898` | `tools/` | s02/s05 | split | schema/effect metadata; unified policy | dispatcher/tool contracts | queued |
| `code.py:882-950` | `permissions/`, `hooks/` | s03/s04 | split | broker outside policy; redacted payload | security/hooks | complete Phase 2 |
| `code.py:290-359` | `skills/` | s07 | adapt | registry keys only; trusted roots | skills | complete Phase 5 |
| `code.py:1007-1059` | `agents/` | s06 | adapt | child capability reduction and cancellation | subagents | complete Phase 5 |
| `code.py:1060-1207` | `context/` | s08/s10 | adapt | internal block visitor and invariants | compaction/context | complete Phase 4 |
| memory prompt fragments | `memory/` | s09 | reimplement | pending approval, scope, provenance | memory | complete Phase 4 |
| `code.py:71-175` | `tasks/` | s12 | adapt | file lock, CAS version, lease | tasks/race | complete Phase 3 |
| `code.py:1269-1337` | `background/` | s13 | adapt | durable state, cancel, reconcile | background/restart | complete Phase 3 |
| `code.py:1338-1534` | `scheduler/` | s14 | split | no import daemon; FakeClock; fire idempotency | scheduler/restart | complete Phase 6 |
| `code.py:498-881` | `teams/`, `teams/protocols/` | s15/s16 | split | durable ack mailbox and explicit state machine | teams/protocols | complete Phase 9 |
| `code.py:124-169` `claim_task`/`complete_task`; `574-619` `scan_unclaimed_tasks`/`idle_poll`; `624-828` `spawn_teammate_thread` | `agents/worker.py`, `tasks/store.py`, `tasks/models.py` | s17 cancellation closure | adapt/semantic only | cooperative runner, execution-identity CAS, confirmed-exit lease release, bounded close | autonomy/tasks/scope regressions | cooperative implemented |
| `code.py:1285-1307` `start_background_task` | `agents/worker.py` hard-runner protocol | background execution boundary | not copied | s20 daemon thread has no cancel/timeout; process/subprocess/container protocols have no concrete Factory adapter | fake hard-runner lifecycle | contract-only; adapters unavailable |
| `code.py:176-276` | `environment/git.py`, `environment/worktree.py` | s18 | split | argv Git, ownership, dirty keep | worktree lifecycle | complete Phase 8 |
| `code.py:1535-1649` | `mcp/manager.py`, `mcp/transports/stdio.py` | s19 | split | minimal env, timeout, atomic publish, policy | MCP stdio/policy | complete Phase 7 |
| `code.py:1629-2123` | `bootstrap.py`, `runtime/factory.py` | s20 | split | dependency injection and feature gates | factory/final matrix | complete Phase 10 |

Migration modes mean:

- **adapt**: preserve a focused state machine or algorithm behind formal types.
- **split**: distribute a monolithic source section across owned modules.
- **reimplement**: preserve required behavior but replace an unsafe or missing
  teaching implementation; the reason must remain recorded here and in the log.

No parent source file is modified. No teaching directory is copied into the
formal project.
