# s20 Cancellation Source Analysis

Source audited read-only: `/mnt/e/Project/learn-claude-code/s20_comprehensive/code.py`.
Line numbers below refer to that file as inspected for this change.

## Findings

1. The s20 autonomy equivalent is `spawn_teammate_thread` (`code.py:624-828`).
   It starts a teammate loop, handles inbox messages before model work
   (`635-651`, `747-805`), then calls `idle_poll` (`585-619`) to prioritize
   messages over claiming the first pending task. `scan_unclaimed_tasks`
   (`574-582`) and `claim_task` (`136-154`) implement the scan/claim sequence.
2. Teammates and background tools run in Python daemon threads
   (`spawn_teammate_thread`, `code.py:826-827`; `start_background_task`,
   `1285-1307`) and invoke Python functions directly. Shell and Git tools use
   `subprocess.run` with a timeout (`193-200`, `389-398`), but there is no common
   autonomous runner abstraction, process boundary, or executor/Future contract.
3. s20 cancellation is not a runner cancellation contract. A teammate observes
   `shutdown_request` only at inbox polling boundaries (`639-643`, `752-765`)
   and exits its outer loop (`805-811`). `cancel_job` (`1467-1474`) only removes
   a scheduled job. Background tool threads have no cancel operation.
4. `idle_poll` has an idle timeout (`585-619`), and individual shell/Git calls
   have `subprocess.run` timeouts, but teammate model/tool execution and
   background tasks have no task deadline or bounded shutdown.
5. s20 has no owner lease. A claimed task remains `in_progress`/owned until
   `complete_task` changes only its status (`157-169`); owner is not released.
   Therefore it neither safely releases a lease while a runner lives nor
   implements lease reconciliation.
6. s20 does not distinguish cooperative and hard cancellation. It has no
   cancellation token and no acknowledgement that an executing callback exited.
7. s20 has no process-tree termination. `subprocess.run(..., timeout=...)`
   (`193-200`, `389-398`) catches timeout but does not create/terminate a process
   group or explicitly reap descendants.
8. s20 Task status is an unrestricted string initially using `pending`,
   `in_progress`, and `completed` (`80-103`, `136-169`). It does not implement
   `cancelling`, `cancelled`, `stuck`, or `cleanup_required` task states.
9. Directly reusable behavior is limited to semantic ordering: dependencies are
   checked before claim (`124-154`), inbox work precedes autonomous claim
   (`585-618`), a successful claim precedes runner work, and completion follows
   runner output (`680-691`). These are adapted behind the Harness TaskStore CAS.
10. Thread spawning, daemon lifetime, global dictionaries, unlocked task files,
    string statuses, and direct handler invocation cannot be copied. The Harness
    instead adds explicit runner modes, cancellation scopes, bounded close,
    owner-checked CAS transitions, and confirmed-exit lease release.
11. `agent_loop` (`1955-2058`) calls the LLM and Python tool handlers directly.
    It has no execution registry, retained invocation handle, active limit, late
    result quarantine, health report, or bounded cooperative close. The daemon
    teammate/background threads (`826-827`, `1305`) and daemon cron threads
    (`1528`, `2094-2095`) are not evidence of hard timeout or resource cleanup.
12. The Harness cooperative bounded-execution manager is therefore a new safety
    constraint: it retains non-daemon invocation handles, reports
    `running`/`cancelling`/`stuck`, limits active calls, discards late results,
    and reports incomplete bounded close. It still cannot kill Python code.

## Boundary conclusion

s20 did not implement hard cancellation, lease-safe cancellation, or autonomous
runner timeout cleanup. Its daemon-thread behavior is only a teaching reference
for scheduling order. Cooperative cancellation in the Harness remains
cooperative: a Python callback that never observes its `ExecutionScope` cannot
be stopped immediately or safely killed as a thread.
Process, subprocess, and container hard-runner interfaces remain contract-only;
no concrete adapter is inherited from s20 or wired into the formal Factory.
