# Task And Bounded Execution Blocker

## Gate failure

The third and final repair round passed the required focused suite (`57 passed`),
and the full suite passed (`404 passed, 5 skipped`). Ruff also passed. The final
mypy gate failed with four errors:

- `runtime/bounded.py:125`: `_Execution[T]` is incompatible with
  `_request_cancel(_Execution[object])`.
- `runtime/bounded.py:134`: the same generic invariance error on the exception
  cleanup path.
- `runtime/bounded.py:157`: `_Execution[T]` is incompatible with
  `_snapshot(_Execution[object])`.
- `runtime/factory.py:49`: `Harness.close` is missing a return type annotation.

No further implementation repair was attempted because the task limits repair
to three rounds.

## Root cause

The execution registry stores heterogeneous generic operation records behind an
object-typed active registry. Python typing treats the mutable generic
`_Execution[T]` as invariant, while the internal cancellation and snapshot
helpers currently accept `_Execution[object]`. Runtime behavior and focused
tests pass, but the helper signatures do not satisfy strict mypy. The Harness
close facade also needs the concrete `ExecutionCloseReport` return annotation.

## Current execution state

- No test execution remains active after the completed pytest runs.
- Blocking regression operations use Events and release them in cleanup paths.
- The working tree contains the uncommitted bounded-execution implementation,
  tests, capability documentation, and this blocker report.
- Commit A for the Task lifecycle fix exists separately as
  `6f2a4384c843a3ce93e3b2cc046b1153814dc4b5`.
- Commit B was not created because all required gates did not pass.

## Implemented but uncommitted bounded-execution behavior

- Factory-owned manager shared by AgentLoop and ToolDispatcher.
- Retained non-daemon cooperative invocation handles.
- `running`, `cancelling`, `completed`, `failed`, and `stuck` states.
- Active limit, health snapshots, bounded close, and late-result discard.
- Explicit hard-deadline tools fail closed before invocation when no hard adapter
  is installed.
- Health reports process, subprocess, and container hard adapters unavailable.

## Repair rounds attempted

1. Added the manager, shared dependency wiring, and behavioral tests. Fixed
   strict-Mock constructor compatibility, deadline classification, and health
   assertion compatibility discovered by the first focused run.
2. Re-ran the bounded/loop/dispatcher/factory scope (`30 passed`) and completed
   capability and s20 documentation.
3. Ran the required expanded focused suite; fixed the remaining plain-Mock
   manager selection and legacy feature-health assertion, then obtained
   `57 passed`. Final full pytest and ruff passed, but strict mypy exposed the
   four errors listed above.

## s20 reference

The read-only source `/mnt/e/Project/learn-claude-code/s20_comprehensive/code.py`
uses daemon threads in `spawn_teammate_thread` (`624-828`),
`start_background_task` (`1285-1307`), and cron startup (`1528`, `2094-2095`).
Its `agent_loop` (`1955-2058`) invokes LLM and tool handlers directly. It does
not retain execution handles, enforce an active limit, provide bounded close or
health, quarantine late results, or implement hard timeout. The registry and
its cooperative lifecycle are Harness safety additions, not ported s20 claims.

## Resolution

The four final gate errors were:

1. Two calls passed `_Execution[T]` to
   `_request_cancel(_Execution[object])`.
2. One call passed `_Execution[T]` to `_snapshot(_Execution[object])`.
3. `Harness.close` had no declared return type.

The execution record is mutable because it stores `result: T | None`, so its
type parameter is correctly invariant. A record producing one result type is
not an `_Execution[object]`. The registry is the only heterogeneous boundary;
it now stores `_Execution[Any]`, while `run` and `run_bounded` retain their
specific `T` input/output contract. `_request_cancel` and `_snapshot` use an
independent `U` because neither helper depends on or changes the result type.
`Harness.close` now returns the manager's concrete `ExecutionCloseReport`.

No covariant mutable generic, `type: ignore`, or new cast workaround was used.
The old insertion cast at the heterogeneous registry boundary was removed.

Final verification:

- Original focused suite: `49 passed`.
- Bounded-execution suite: `8 passed`.
- Full suite: `404 passed, 5 skipped`.
- Ruff: passed.
- Mypy: `Success: no issues found in 114 source files`.
- `git diff --check main...HEAD`: passed.

Commit B subject: `fix: track and bound cooperative runtime executions`.
The authoritative hash is recorded by Git and in the final task report; a
commit cannot embed its own final hash because changing that content changes the
hash itself.
