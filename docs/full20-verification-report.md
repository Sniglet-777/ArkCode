# Full20 Verification Report

## Git

- Branch: `feat/full-20-harness`
- Baseline: `7c6a028561a0e1a8eb042982265fc62f38201b3c`
- Baseline tag: `harness-mvp-before-full20-20260710-175809`
- Bootstrap commit: `085ebf5`
- Offline bundle: `/mnt/e/Project/Code-Agent-Harness-before-full20.bundle`

## Final Gates

```text
python3 -m pytest -q
347 passed, 5 skipped

critical security/restart/MCP/worktree/multi-agent/subagent integration
13 passed

python3 -m ruff check code_agent_harness tests
All checks passed

python3 -m mypy code_agent_harness
Success: no issues found in 112 source files

FakeLLM CLI smoke
exit 0; tools/status/tasks/jobs/mcp rendered; environment closed
```

The five skips are Docker integration tests. `docker info` failed because this
WSL user lacks access to `unix:///var/run/docker.sock`; tests are not mocked or
reported as passed.

## Phase Commits

| Stage | Commit |
|---|---|
| Bootstrap report | `085ebf5` |
| Phase 0 | `55a8a14` |
| Phase 1 | `9f1ecca` |
| Phase 2 | `e5020d0` |
| Phase 3 | `786170f` |
| Phase 4 | `69ec5ab` |
| Phase 5 | `e675ac5` |
| Phase 6 | `1a0db5c` |
| Phase 7 | `28b9c6a` |
| Phase 8 | `e15a292` |
| Phase 9 | `a45d32a` |
| Phase 10 | `a6e127d` |

## Migration Accounting

Classification applies to target Python files with substantive s20 behavior;
package `__init__` files and small compatibility-only edits are excluded.

- Verbatim s20 files: 0.
- Adapted migration files: 18.
- Split/merged migration files: 24.
- Reimplemented files: 8.

Reimplemented safety/architecture files are `persistence/redaction.py`,
`memory/models.py`, `memory/store.py`, `runtime/factory.py`,
`permissions/approval.py`, `persistence/checkpoint.py`,
`persistence/worktree_store.py`, and `tools/validation.py`. The teaching source
either has no equivalent or uses global/provider-specific/non-durable behavior.

## Review Priorities And Limits

Review first: `runtime/loop.py`, `tools/dispatcher.py`,
`permissions/approval.py`, `environment/process.py`, `environment/worktree.py`,
`mcp/transports/stdio.py`, `teams/mailbox.py`, and `agents/worker.py`.

Remaining limits: Docker was not live-tested on this host; LocalEnvironment is
not a sandbox; MCP HTTP/OAuth is outside Phase 7; worktree merge stays manual;
the legacy block compatibility field remains for one release.
