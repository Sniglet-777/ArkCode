# Full20 Migration Log

## Phase 0 - Deterministic Baseline And Compatibility Gate

- Source reference: parent README and `s20_comprehensive/code.py` were verified
  as the canonical endpoint; direct parent tests cover only todo normalization
  and compaction tool-pair behavior.
- Target changes: deterministic FakeLLM test fixture, provider-isolation
  regression, conservative backslash path rejection, and existing lint/type
  corrections.
- Migration classification: existing formal implementation retained; no s20
  production code copied in this phase.
- Safety adaptation: policy rejects path syntax whose meaning differs between
  POSIX execution and Windows parsing.
- Baseline before repair: 288 passed, 2 failed, 5 deselected; ruff 2 findings;
  mypy 1 finding.
- Verification after repair: 291 passed, 5 deselected; ruff passed; mypy passed
  for 72 source files.
- Status: complete.

Future phase entries append here; completed entries are not rewritten to hide
failed attempts or safety-driven deviations from the teaching source.

## Phase 1 - Provider-Neutral Runtime And Bounded Recovery

- s20 source: `code.py:1942-2060` loop and `code.py:1208-1268` recovery.
- Target: `llm/models.py`, Anthropic/OpenAI adapters,
  `runtime/execution_scope.py`, cancellation, and the existing loop.
- Migration classification: split/adapt.
- Safety adaptation: provider dictionaries stay in adapters; runtime uses typed
  blocks. Execution checks cancellation, deadline, turn budget, and tool budget.
  The retry request factory rebuilds each request with the active fallback model.
- Compatibility: legacy block dictionaries remain accepted for one release by
  the model compatibility field; newly created runtime messages use typed blocks.
- Repair rounds: old private adapter helper restored at the adapter boundary;
  old identity-preserving wire tests retained; optional OpenAI import made lazy.
- Verification: adapter/runtime/recovery 62 passed; full non-Docker 298 passed,
  5 deselected; ruff and mypy passed (75 source files).
- Status: complete.

## Phase 2 - Permission, Approval, Paths, Shell, And Redaction

- s20 source: `code.py:882-950` permission/hooks behavior.
- Target: `permissions/approval.py`, configured PolicyEngine/ShellPolicy,
  dispatcher broker integration, and `persistence/redaction.py`.
- Migration classification: split/adapt; no string hook is treated as the sole
  authorization boundary.
- Safety adaptation: ASK grants bind request id, canonical input digest, and
  expiry. Noninteractive execution denies. Transcript, artifact, and hook
  payload persistence is recursively redacted. Backslash and symlink escapes
  remain fail closed.
- Repair rounds: one stable network-ASK reason string was restored after a
  compatibility assertion; decision behavior did not change.
- Verification: security/permission/hook/dispatcher 132 passed; CLI smoke exit
  0; full non-Docker 304 passed, 5 deselected; ruff and mypy passed (77 sources).
- Status: complete.

## Phase 3 - ChangeSet, Checkpoint, Resume, And Durable State

- s20 source: task `code.py:71-175` and background `code.py:1269-1337`.
- Target: `environment/transaction.py`, `persistence/checkpoint.py`, locked
  JsonStore, versioned/leased TaskStore, and durable BackgroundJobManager.
- Migration classification: split/adapt.
- Safety adaptation: atomic replace and before-image rollback; schema-gated
  provider-neutral checkpoint; fcntl/thread lock CAS claim; startup running jobs
  reconcile to LOST; cancellable local process groups use finite TERM/KILL waits.
- Repair rounds: a full regression warning exposed an uncaught process-launch
  error in a worker thread. It is now normalized to FAILED and manager close
  cancels/joins active workers; the clean rerun produced no warning.
- Verification: transaction/task/background/resume 10 passed; full non-Docker
  313 passed, 5 deselected; ruff and mypy passed (79 sources).
- Status: complete.

## Phase 4 - Complete Existing P1 Capabilities

- s20 sources: tools/todo `code.py:379-497`, hooks `882-950`, compaction
  `1060-1207`, prompt `360-378`, and memory prompt fragments.
- Targets: tool validation/effects, persistent agent-scoped TodoStore, complete
  session hook lifecycle and subprocess executor, token/invariant contracts,
  ContextSection trust boundaries, and versioned MemoryCatalog.
- Migration classification: split/adapt, except memory catalog reimplemented
  because s20 has no safe pending/approval/provenance store.
- Safety adaptation: invalid inputs stop before hooks/effects; untrusted context
  is delimited and budgeted; orphan tool results fail validation; memory secrets
  are rejected and candidates remain pending until explicit approval.
- Verification: focused P1 96 passed; full non-Docker 322 passed, 5 deselected;
  ruff and mypy passed (88 sources).
- Status: complete.

## Phase 5 - Skill Loading And Subagent

- s20 sources: skills `code.py:290-359`; subagent `1007-1059`.
- Targets: `skills/registry.py` and `agents/supervisor.py`.
- Migration classification: adapt/split.
- Safety adaptation: trusted-root realpath scan, registry-key loading, body not
  included in catalog, requested tools must fit scope; child capabilities only
  shrink, recursion/child count are bounded, cancellation is inherited, and
  parent receives a structured summary rather than child history.
- Verification: focused/integration 6 passed; full non-Docker 328 passed,
  5 deselected; ruff and mypy passed (92 sources).
- Status: complete.

## Phase 6 - Durable Cron

- s20 source: `code.py:1338-1534` parser/store/scheduler.
- Target: `scheduler/` clock, parser, models, store, and explicit engine.
- Migration classification: split/adapt.
- Safety adaptation: no import-time thread or real sleep; injected clock, bounded
  run budget, durable trigger before execution, deterministic fire id prevents
  duplicate execution across restart.
- Verification: focused/restart 4 passed; full non-Docker 332 passed,
  5 deselected; ruff and mypy passed (98 sources).
- Status: complete.

## Phase 7 - MCP Stdio

- s20 source: `code.py:1535-1649` discovery/tool-pool assembly.
- Targets: stdio JSON-RPC transport, MCP manager, atomic tool namespace replace,
  lifecycle disconnect, and MCP policy default ASK.
- Migration classification: split/adapt.
- Safety adaptation: argv process launch, minimal allowlisted environment,
  bounded request timeout, response id check, atomic publish after discovery,
  disconnect revokes the complete server namespace.
- Verification: adapter/policy/stdio 3 passed; full non-Docker 334 passed,
  5 deselected; ruff and mypy passed (101 sources).
- Status: complete.

## Phase 8 - Worktree Isolation

- s20 source: `code.py:176-276` Git/worktree lifecycle.
- Targets: argv `GitRunner`, durable WorktreeStore/Record, manager and environment.
- Migration classification: split/adapt.
- Safety adaptation: validated names/realpaths, no shell Git, owner/task/base
  recorded, dirty or ahead worktrees become kept and cannot be silently removed,
  startup reconcile marks missing records.
- Verification: unit/real Git lifecycle 2 passed; full non-Docker 336 passed,
  5 deselected; ruff and mypy passed (104 sources).
- Status: complete.

## Phase 9 - Agent Team And Team Protocol

- s20 source: `code.py:498-881` MessageBus, teammates, and protocol state.
- Targets: durable mailbox, coordinator identity/worktree gate, and protocol engine.
- Migration classification: split/adapt.
- Safety adaptation: receive never unlinks; immutable ids and durable target-only
  ack; write members require worktree binding; protocol response matches sender,
  target, type, digest and expiry and is idempotent.
- Verification: mailbox/protocol/isolation 4 passed; full non-Docker 340 passed,
  5 deselected; ruff and mypy passed (109 sources).
- Status: complete.

## Phase 10 - Autonomous Agent And Comprehensive Acceptance

- s20 sources: idle/autonomy `code.py:574-623,2070-2087` and assembly
  `1629-2123`.
- Targets: `agents/worker.py`, `runtime/factory.py`, `bootstrap.py` and final docs.
- Migration classification: split/adapt.
- Safety adaptation: supervised finite step rather than unbounded sleep loop;
  atomic TaskStore claim, hard task/runtime budgets, pause/cancel/heartbeat,
  write-worktree requirement, feature dependency validation and safe defaults.
- Final first full run: 347 passed, 5 Docker failures caused by socket permission.
  Marker gating was repaired to probe `docker info`; final run is 347 passed,
  5 explicitly skipped. Critical integration 13 passed; CLI/ruff/mypy passed.
- Status: complete.

## Cancellation Contract Closure

- s20 sources audited: `claim_task`/`complete_task` (`code.py:136-169`),
  `scan_unclaimed_tasks`/`idle_poll` (`574-619`), `spawn_teammate_thread`
  (`624-828`), and `start_background_task` (`1285-1307`).
- Migration classification: claim-before-run and inbox-before-claim ordering are
  adapted. No cancellation implementation is copied because s20 has no token,
  deadline acknowledgement, lease, hard runner, or process-tree termination.
- Harness safety additions: `RunnerMode`, cooperative non-daemon runner handles,
  hard-runner terminate/grace/kill/wait/close protocol, `cancelling` and `stuck`,
  persisted execution activity, CAS lifecycle transitions, bounded close health,
  and rejection of side-effecting deadline work on cooperative runners.
- Cooperative guarantee: cancellation blocks new scoped LLM/tool effects and
  requests callback exit; owner/lease release occurs only after observed return.
  It cannot forcibly terminate Python code that ignores the token.
- Hard-runner guarantee: the formal boundary requests terminate, waits a finite
  grace, kills, waits for confirmed exit, and closes resources before release.
  Concrete process/container adapters remain responsible for whole-tree cleanup.
- Verification boundary: fake hard runner is covered. Real Docker cancellation
  and real external process-tree behavior are CANNOT VERIFY on this host.

## Third Review - Task And Bounded Execution Boundaries

- Task lifecycle writes now use one explicit transition table. Claim creates the
  execution identity atomically; runtime transitions compare owner, execution id,
  current status, and allowed target while holding the TaskStore lock. Public
  `task_update` edits metadata only and cannot write runtime lifecycle fields.
- LLM and tool Python calls now share one Factory-owned
  `BoundedExecutionManager`. Cooperative calls use retained non-daemon handles,
  an active limit, health snapshots, bounded close, and late-result discard.
  Timeout/cancel means `cancelling`, not that Python code was forcibly stopped.
- Tools explicitly requiring hard deadline semantics fail closed before their
  function starts because no concrete hard adapter is installed.
- s20 comparison: `agent_loop` invokes LLM/tools directly; teammate, background,
  and cron work uses daemon threads without retained handles or hard timeout.
  The execution registry and lifecycle/execution-id CAS are Harness additions.
- Capability boundary: cooperative cancellation and tracked bounded execution are
  implemented. Process, subprocess, and container hard runners are contract-only
  and adapter unavailable. Real Docker daemon behavior remains CANNOT VERIFY.
- Blocker resolution: heterogeneous execution storage erases result type only at
  `_Execution[Any]`; generic helpers preserve arbitrary result types. Final gates:
  focused `49 + 8` passed, full `404 passed, 5 skipped`, ruff and mypy passed.
