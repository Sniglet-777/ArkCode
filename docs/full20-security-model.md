# Full20 Security Model

## Invariants

1. Every external effect enters ToolDispatcher, schema validation, hooks,
   PolicyEngine and ApprovalBroker.
2. ASK grants bind a unique request id, canonical input digest and expiry.
   Non-TTY execution denies.
3. Path resolution is workspace-realpath bounded. Backslashes are rejected to
   avoid cross-platform ambiguity; symlink escape and `.git` writes are denied.
4. Shell execution is trusted-local, not a sandbox. Destructive commands deny;
   install/network/default shell decisions are configured. Docker remains the
   stronger optional profile.
5. Transcript, artifact and hook payloads pass recursive redaction before
   persistence or subprocess delivery.
6. MCP starts with minimal environment, performs initialize, checks response
   ids/timeouts, publishes tools atomically and defaults every external tool to
   ASK. Disconnect revokes its whole namespace.
7. Child capabilities only shrink. Team writers require worktree binding.
   Dirty or ahead worktrees are kept, never force removed.
8. Autonomous workers have task/runtime budgets, pause/cancel and no-task idle
   behavior that does not invoke a model or runner.
9. LLM and Python tool calls share a bounded cooperative execution registry.
   Deadline/cancel retains live handles and late results are discarded; health
   and bounded close never describe an uncooperative thread as stopped.

## Residual Trust

- LocalEnvironment executes a shell on the host and is only suitable for a
  trusted repository. Use Docker on a runner with daemon permission.
- Secret pattern redaction is defense in depth, not a substitute for excluding
  secret files and minimizing tool inputs.
- Worktree merge is deliberately a human review operation; no automatic merge
  or force cleanup is implemented.
- Cooperative Python execution cannot be forcibly terminated. Tools requiring a
  hard deadline fail closed while process/subprocess/container adapters remain
  unavailable. Docker daemon behavior is CANNOT VERIFY on this host.
