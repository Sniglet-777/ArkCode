# s20 Source Inventory

Canonical source selection was verified from the parent repository README, the
root lesson layout, the executable entry point, imports, and available tests.
The canonical comprehensive source is read-only:

`/mnt/e/Project/learn-claude-code/s20_comprehensive/code.py`

It is a 2,123-line teaching implementation. It imports Anthropic directly,
creates mutable stores at import time, starts daemon-style services, and keeps
provider wire dictionaries in the loop. The inventory below preserves behavior
and test intent while routing production code into the formal package.

| Capability | s20 source | Main symbols | Formal target | Parent tests | Strategy | Status |
|---|---|---|---|---|---|---|
| s01 loop | `code.py:1942-2060` | `call_llm`, `agent_loop` | `runtime/`, `llm/` | loop suites | split/adapt | complete Phase 1 |
| s02 tools | `code.py:379-497,1717-1898` | handlers, tool pool | `tools/` | dispatcher suites | split/adapt | partial baseline |
| s03 permission | `code.py:882-930` | `permission_hook` | `permissions/` | permission suites | adapt | complete Phase 2 |
| s04 hooks | `code.py:882-950` | hook registry/trigger | `hooks/` | hook suites | adapt | complete Phase 4 |
| s05 todo | `code.py:460-497` | `_normalize_todos`, `run_todo_write` | `tasks/todo_store.py` | parent todo regression | adapt | complete Phase 4 |
| s06 subagent | `code.py:1007-1059` | `spawn_subagent` | `agents/` | integration flow | split/adapt | complete Phase 5 |
| s07 skills | `code.py:290-359` | scan/list/load | `skills/` | skill security | adapt | complete Phase 5 |
| s08 compact | `code.py:1060-1207` | budget/snip/micro/summary | `context/` | parent pair tests | adapt | complete Phase 4 |
| s09 memory | prompt/update sections | memory context | `memory/` | memory suites | reimplement | complete Phase 4 |
| s10 prompt | `code.py:360-378,1899-1925` | prompt/context assembly | `context/sources.py` | context suites | adapt | complete Phase 4 |
| s11 recovery | `code.py:1208-1268,1942-2059` | retry/recovery | `runtime/` | recovery suites | adapt | complete Phase 1 |
| s12 tasks | `code.py:71-175` | task CRUD/claim | `tasks/` | task suites | adapt | complete Phase 3 |
| s13 background | `code.py:1269-1337` | start/collect | `background/` | background suites | split/adapt | complete Phase 3 |
| s14 cron | `code.py:1338-1534` | parser/store/daemon | `scheduler/` | restart/idempotency | split/adapt | complete Phase 6 |
| s15 teams | `code.py:498-830` | bus/teammate lifecycle | `teams/` | mailbox/isolation | split/adapt | complete Phase 9 |
| s16 protocols | `code.py:526-573,831-881` | protocol state/requests | `teams/protocols/` | state/idempotency | split/adapt | complete Phase 9 |
| s17 autonomy | `code.py:574-623,2070-2087` | idle poll/autorun | `agents/worker.py` | budget/pause/claim | split/adapt | complete Phase 10 |
| s18 worktree | `code.py:176-276,1650-1660` | Git/worktree lifecycle | `environment/worktree.py` | real Git lifecycle | adapt | complete Phase 8 |
| s19 MCP | `code.py:1535-1649,1717-1720` | client/discovery/pool | `mcp/` | stdio/policy | split/adapt | complete Phase 7 |
| s20 assembly | `code.py:1629-2123` | pool/context/CLI | `bootstrap.py`, factory | final matrix | split/adapt | complete Phase 10 |

The parent tests that directly load s20 are
`tests/test_todo_write_string_input.py` and
`tests/test_compaction_tool_pairs.py`. Formal acceptance therefore relies on the
target repository's contract, security, restart, and integration tests rather
than assuming the teaching file is production-complete.
