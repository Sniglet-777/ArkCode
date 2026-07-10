# Full20 Operations

## Core CLI

```bash
cd /mnt/e/Project/Code-Agent-Harness-full20
HARNESS_PROVIDER=fake python3 -m code_agent_harness
```

The normal CLI starts no scheduler or autonomous loop. Service owners call one
`SchedulerEngine.tick()` or `AutonomousWorker.step()` per supervised iteration.

## Quality Gates

```bash
python3 -m pytest -q
python3 -m ruff check code_agent_harness tests
python3 -m mypy code_agent_harness
```

Docker tests are marked and automatically skip when `docker info` proves that
the daemon/socket is unavailable. Run them on an authorized runner with:

```bash
python3 -m pytest -q -m docker
```

## Recovery

- Resume sessions from `.harness/checkpoints/`; unknown schemas fail closed.
- Startup marks orphan background jobs LOST rather than reporting false RUNNING.
- Scheduler trigger ids prevent a restart from replaying the same minute fire.
- `WorktreeManager.reconcile()` marks missing active directories; dirty records
  remain kept for manual inspection.
- Global autonomous stop is `pause()` then `cancel()`; no new claims occur.

Before rollback, preserve `.harness/`, active worktrees and the Git bundle. Use
`git revert <phase-commit>` rather than reset/rebase/clean.
