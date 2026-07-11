# Full20 Architecture

## Runtime Shape

```text
CLI/API -> HarnessFactory -> AgentLoop -> ContextManager -> LLM adapter
                         \-> BoundedExecutionManager -> retained LLM/tool handles
                         \-> ToolDispatcher -> hooks -> policy -> approval
                                            -> Environment -> tool/MCP
                         \-> transcript/checkpoint/artifact redaction

durable services: TaskStore -> Background -> Scheduler
                  WorktreeStore -> AgentSupervisor -> Team/Mailbox/Protocol
                                                    -> AutonomousWorker.step
```

The core loop owns orchestration only. Provider blocks live in `llm/models.py`;
Anthropic/OpenAI wire dictionaries live in their adapters. `ExecutionScope`
owns identity, capability, turn/tool/deadline limits and cancellation.
`HarnessServices` owns one `BoundedExecutionManager`; AgentLoop and
ToolDispatcher share it. Cooperative timeout moves a live call to cancelling,
retains its handle, and discards any late result. Health and bounded close expose
unexited calls, with a fixed active limit.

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
