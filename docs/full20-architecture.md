# Full20 Architecture

## Runtime Shape

The interactive CLI starts the loop with `build_loop()` and `build_services()`.
`HarnessFactory` uses the same builders and can attach optional services.

```mermaid
flowchart TD
    U["CLI input"] --> L["AgentLoop"]
    L -->|"Read history and append results"| S["AgentSession"]
    L --> C["ContextManager"]
    C --> M["Model adapter"]
    M -->|"Response"| L
    L -->|"Tool call"| D["ToolDispatcher"]
    D --> P["Validation, hooks and policy"]
    P -->|"Allow or approve"| E["Tool execution"]
    P -->|"Reject"| L
    E -->|"Tool result"| L
    L -->|"Final answer"| U
    L --> J[("JSONL transcript")]
    D --> J
```

The core loop owns orchestration only. Provider blocks live in `llm/models.py`;
Anthropic/OpenAI wire dictionaries live in their adapters. `ExecutionScope`
owns identity, capability, turn/tool/deadline limits and cancellation.
`HarnessServices` owns one `BoundedExecutionManager`; AgentLoop and
ToolDispatcher share it. Cooperative timeout moves a live call to cancelling,
retains its handle, and discards any late result. Health and bounded close expose
unexited calls, with a fixed active limit.

## Context and workspace memory

`ContextManager` builds model requests from session history, an AST repository
map, workspace memory in `.harness/memory.md` and background job notifications.
The compaction pipeline applies a tool-output budget, trims history, replaces
old tool results with placeholders and invokes model summarization if the
request is still over budget. The pipeline checks tool-call/result pairing.

The [compaction microbenchmark](../benchmark.py) used a fixed synthetic sample.
The estimated serialized message text decreased from 601,240 to 81,369 bytes
(7.39:1). The [memory tests](../tests/test_memory_system.py) cover reading stored
project facts and injecting workspace memory into the system prompt.

## Durable Boundaries

- JsonStore uses atomic replace and a process/thread lock for transactions.
- Checkpoint stores schema-versioned provider-neutral messages and active refs.
- Tasks use version, owner and lease with an atomic claim section.
- Background jobs persist every transition and reconcile orphan running records.
- Scheduler persists a deterministic fire id before invoking its runner.
- Mailbox messages are immutable until target ack; receive never deletes.
- Worktree records retain owner, task, branch and base commit.

## Feature Composition

`FeatureSet` defaults every P2/P3 feature off. Teams require agents and
worktrees; autonomy requires teams and worktrees. Invalid combinations fail
before runtime construction. Scheduler and autonomy expose finite `tick()` or
`step()` calls; imports and the normal REPL start no service daemon.
Process, subprocess, and container hard-runner protocols are contract-only and
have no concrete Factory adapter; requests requiring them fail closed.
