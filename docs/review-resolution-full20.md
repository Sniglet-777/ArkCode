# Full20 Review Resolution

Status: fixed in `feat/full-20-harness`; `main` was not merged.

| Review issue | Root cause | Fix files | Regression test | Commit | Status |
|---|---|---|---|---|---|
| Scope could dispatch unauthorized effects | Loop forwarded calls without effect check | `runtime/loop.py`, `tools/dispatcher.py` | `test_scope_limits_turns_and_effect_dispatch` | R1 | fixed |
| Scope turn budget ignored | Loop used only its own limit | `runtime/loop.py` | `test_scope_limits_turns_and_effect_dispatch` | R1 | fixed |
| Child depth spoofable | Spawn trusted `AgentSpec.depth` | `runtime/execution_scope.py`, `agents/supervisor.py` | `test_nested_depth_is_parent_derived` | R1 | fixed |
| Write isolation inferred from description | Worker scanned free text | `tasks/models.py`, `tasks/store.py`, `agents/worker.py` | `test_worker_enforces_structured_write_effect_and_releases_lease` | R1 | fixed |
| Team fake worktree accepted | Coordinator checked only non-empty ID | `teams/coordinator.py` | existing team isolation tests plus active-store validation | R1 | fixed |
| Stale task writes lost | Save incremented without CAS | `tasks/store.py` | `test_expired_lease_reclaimed_and_stale_save_rejected` | R2 | fixed |
| Expired claims stranded | Claim required pending and no owner | `tasks/store.py` | `test_expired_lease_reclaimed_and_stale_save_rejected` | R2 | fixed |
| Worktree/task binding diverged | Create wrote only worktree record | `environment/worktree.py`, `persistence/worktree_store.py` | worktree lifecycle and binding coverage | R2 | fixed |
| Worker leaked claims on failure/cancel/timeout | Runner was synchronous and unhandled | `agents/worker.py` | worker autonomy coverage | R2 | fixed |
| Worker runner unbounded | No deadline join or cancellation observation | `agents/worker.py` | worker timeout/cancel coverage | R2 | fixed |
| Docker cancellation did not stop execution | Runner blocked without monitor | `environment/docker.py` | `test_docker_background_cancel_stops_container` | R3 | fixed |
| Running subagent cancellation was ineffective | Only `Future.cancel()` was used | `agents/supervisor.py` | supervisor cancellation coverage | R3 | fixed |
| MCP timeout hung in executor shutdown | Context manager waited for blocked reader | `mcp/transports/stdio.py` | `test_silent_mcp_timeout_closes_process` | R3 | fixed |
| MCP stderr could deadlock stdout | stderr pipe was never drained | `mcp/transports/stdio.py` | stdio transport coverage | R3 | fixed |
| Hook timeout left descendants alive | Direct subprocess timeout lacked process group | `hooks/subprocess_executor.py` | hook timeout coverage | R3 | fixed |
| OpenAI resent compacted blocks | Adapter serialized stale `message.blocks` | `llm/openai_client.py` | `test_openai_uses_compacted_legacy_blocks` | R4 | fixed |
| Factory only reported feature flags | Feature services were not constructed | `runtime/factory.py` | `test_factory_exposes_enabled_services` | R4 | fixed |
| MCP publication was non-transactional | Registry mutated before discovery completed | `mcp/manager.py` | MCP manager failure/replacement coverage | R4 | fixed |
| Cron weekday was Python-native | Monday=0 was passed to cron | `scheduler/parser.py` | `test_cron_sunday_and_trust_close` | R4 | fixed |
| Trust closing tags were malformed | Closing tag omitted trust qualifier | `context/sources.py` | `test_cron_sunday_and_trust_close` | R4 | fixed |

## Verification boundary

Local unit, integration, ruff, and mypy checks pass. Docker tests using a real daemon and tests against a real external MCP server were not run in this environment; the deterministic fake-client and subprocess tests cover command construction, cancellation signaling, timeout cleanup, and protocol behavior.
