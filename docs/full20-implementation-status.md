# Full 20 Harness Implementation Status

> 状态日期：2026-07-10
>
> 本文件是实施看板和阶段门禁。完整接口与逐课验收定义见 `docs/完整20课能力规格.md`。
>
> Phase 0 已于 2026-07-10 实施并通过门禁；后续 Phase 仍以本文件定义为准。

## 1. 状态口径

| 状态 | 定义 |
|---|---|
| 已完整实现 | 当前正式模块内存在端到端闭环，核心测试不依赖真实 LLM |
| 部分实现 | 有真实运行路径，但缺少关键安全、持久化、生命周期或验收闭环 |
| 只有设计 | 仅文档、类型骨架、配置占位或 mock 特例，不能满足该课完整定义 |
| 未实现 | 当前正式 runtime 没有对应模块或可调用路径 |

“父项目有示例代码”不改变当前状态；父项目 s01～s20 是参考输入，不属于 `Code-Agent-Harness` 正式实现。

## 2. 当前基线

### 2.1 架构基线

- 主链路已存在：CLI -> `AgentSession` -> `AgentLoop` -> `ContextManager` -> `LLMClient` -> `ToolDispatcher` -> `PolicyEngine`/Environment -> `TranscriptStore`。
- 14 个内置工具已注册：文件、搜索、shell、todo、持久 task、background、mock MCP。
- 当前真实 provider 是 Anthropic 和 Fake；OpenAI `complete()` 固定抛错且 CLI 不接受 `openai`。
- 核心消息的 `raw_content_blocks` 是 Anthropic 结构泄漏，违反完整实现的 provider-neutral 目标。
- 当前高级能力中没有 subagent、skills、cron、teams、protocols、autonomy 或 worktree。

### 2.2 测试基线

能力审计时的原始结果：

```text
pytest -q
278 passed, 17 failed

HARNESS_PROVIDER=fake pytest -q -m 'not docker'
288 passed, 2 failed, 5 deselected
```

失败归因：

1. 5 个 Docker integration 因当前用户无 Docker socket 权限；能力不能宣称已在本机真实验证。
2. 10 个 scenario 测试受 provider 环境/测试顺序污染，假定 FakeLLM 却得到 AnthropicClient。
3. 2 个 security 测试暴露 POSIX 下 Windows 反斜杠 traversal 未拒绝，这是必须修复的真实缺口。

实施门禁：现有已通过测试不得回归；Phase 0 首先消除测试环境污染并让非 Docker suite 全绿，Phase 2 修复安全负向用例。Docker 测试只能在有权限的 runner 上作为条件门禁。

Phase 0 实际门禁结果：

```text
HARNESS_PROVIDER=fake pytest -q -m 'not docker'
291 passed, 5 deselected
ruff: passed
mypy: passed (72 source files)
```

Phase 1 实际门禁结果：provider-neutral typed blocks、OpenAI/Anthropic adapter、
ExecutionScope/cancellation/budget 和 fallback request factory 已实现；专项 62 passed，
完整非 Docker 298 passed、5 deselected，ruff/mypy 通过。

Phase 2 实际门禁结果：ApprovalBroker、配置接线、路径 fail-closed 和统一脱敏已实现；
安全专项 132 passed，完整非 Docker 304 passed、5 deselected，CLI smoke、ruff、mypy 通过。

Phase 3 实际门禁结果：ChangeSet/rollback、checkpoint/resume、task CAS lease、durable
background/reconcile/cancel 已实现；专项 10 passed，完整非 Docker 313 passed、
5 deselected，ruff/mypy 通过且无后台线程 warning。

Phase 4 实际门禁结果：tool schema/effect、完整 hook 生命周期、todo、ContextSection、
token/invariant 和审批式 memory catalog 已实现；专项 96 passed，完整非 Docker
322 passed、5 deselected，ruff/mypy 通过。

Phase 5 实际门禁结果：trusted skill registry/load 与 bounded subagent supervisor 已实现；
专项/集成 6 passed，完整非 Docker 328 passed、5 deselected，ruff/mypy 通过。

Phase 6 实际门禁结果：显式 durable scheduler、FakeClock 和 fire-key 幂等已实现；
专项/重启 4 passed，完整非 Docker 332 passed、5 deselected，ruff/mypy 通过。

Phase 7 实际门禁结果：stdio JSON-RPC、原子 namespace publish/disconnect 和 MCP
默认 ASK 已实现；专项/集成 3 passed，完整非 Docker 334 passed、5 deselected，
ruff/mypy 通过。

Phase 8 实际门禁结果：argv Git、durable worktree registry、dirty/ahead keep 和
reconcile 已实现；真实 Git 生命周期 2 passed，完整非 Docker 336 passed、
5 deselected，ruff/mypy 通过。

Phase 9 实际门禁结果：durable ack mailbox、worktree-gated team 与 scoped protocol
状态机已实现；专项/隔离 4 passed，完整非 Docker 340 passed、5 deselected，
ruff/mypy 通过。

Phase 10 实际门禁结果：bounded autonomous worker、feature-gated HarnessFactory 和
最终文档已实现；最终全量 347 passed、5 Docker 条件 skip，关键集成 13 passed，
CLI smoke、ruff、mypy 112 源文件全部通过。

## 3. s01～s20 状态总表

| 编号 | 能力 | 当前状态 | 关键证据 | 目标阶段 | 进入条件 |
|---|---|---|---|---|---|
| s01 | Agent Loop | 部分实现 | `runtime/loop.py`; provider raw block 泄漏、无 resume/cancel | P0-1/P0-3 | 无 |
| s02 | Tool Use | 部分实现 | 14 工具和 dispatcher 可用；无统一 schema/effect contract | P0-1/P1-4 | s01 neutral model |
| s03 | Permission | 部分实现 | allow/deny 有效；ASK 无 broker；路径负测失败 | P0-2 | s02 effect metadata |
| s04 | Hooks | 部分实现 | 四类调用；SessionStart/End/no-op executor | P1-4 | events/redaction |
| s05 | TodoWrite | 部分实现 | session 内列表；未注入/展示/持久 | P1-4 | context source/session id |
| s06 | Subagent | 未实现 | 无 `agents/` | P2-5 | s01/s02/s03 + scope/cancel/checkpoint |
| s07 | Skill Loading | 未实现 | 无 registry/tool | P2-5 | s10 source + s02 registry |
| s08 | Context Compact | 部分实现 | 四层管线存在；字符预算/异常/聚合缺口 | P1-4 | provider-neutral blocks/redaction |
| s09 | Memory | 部分实现 | 单文件全量注入；无 selection/extraction/consolidation | P1-4 | context budget/redaction/checkpoint |
| s10 | System Prompt | 已完整实现 | `PromptBuilder`/`ContextManager` 动态组装 | P1-4 扩展 | provider-neutral source contract |
| s11 | Error Recovery | 部分实现 | retry/compact/continuation；fallback model 未生效 | P0-1/P1-4 | request factory/checkpoint |
| s12 | Task System | 部分实现 | JSON task/依赖；无 CAS claim/lease/cycle | P0-3/P1-4 | durable transaction/agent identity |
| s13 | Background Tasks | 部分实现 | daemon thread/artifact/通知；无持久/cancel/reconcile | P0-3/P1-4 | durable store/cancellation |
| s14 | Cron Scheduler | 未实现 | 无 `scheduler/` | P2-6 | s11/s12/s13 + resume/FakeClock |
| s15 | Agent Teams | 未实现 | 无 `teams/` | P3-9 | s06/s12/s18 + reliable mailbox |
| s16 | Team Protocols | 未实现 | 无 protocol state | P3-9 | s15 + checkpoint |
| s17 | Autonomous Agents | 未实现 | 无 worker/heartbeat/budget loop | P3-10 | s12/s15/s16/s18 + budgets |
| s18 | Worktree Isolation | 只有设计 | `详细设计.md` 仅列未来 Environment | P2-8 | safe Git/approval/task transaction |
| s19 | MCP Plugin | 部分实现 | mock adapter 可用；CLI 特例注册、无 transport/policy | P2-7 | dynamic registry + ASK/redaction |
| s20 | Comprehensive Harness | 部分实现 | `cli.build_loop()` 只组装单 Agent 子集 | P3-10 | 各 feature gate 验收完成 |

## 4. 依赖顺序与禁止并行项

### 4.1 主依赖链

```text
provider-neutral runtime / ExecutionScope / cancellation
  ├─> skill loading
  ├─> subagent ────────────────┐
  └─> checkpoint/resume        │
                               v
policy + ASK + redaction -> worktree -> agent team -> team protocol -> autonomy
             │               ^         ^
             └─> MCP         │         │
task CAS/lease ───────────────┘         │
task + durable background + resume -> cron ────────────────────────┘
```

### 4.2 不得乱做的组合

- 不得在 provider-neutral message 完成前新增第二套 team/subagent loop，否则会扩大 provider 格式泄漏。
- 不得在 approval broker/MCP policy/redaction 前接真实 MCP transport。
- 不得在 task 原子 claim 和 reliable mailbox 前实现 team/autonomy。
- 不得在 worktree/ChangeSet 前允许多个写型 Agent 并行。
- 不得用 daemon thread 直接实现 cron；先完成 durable job、checkpoint 和 startup reconcile。
- 不得把 team protocol 与 team 一次性写成全局 dict；先让 mailbox 和 protocol state 可持久、可幂等。
- 不得在硬预算、cancel、heartbeat、circuit breaker 之前开启 autonomous mode。

可以并行的仅是接口稳定后的独立支线：skill loading 与只读 subagent 测试；cron parser 与 MCP stdio adapter；但接线仍按阶段门禁顺序合并。

## 5. 优先级分层

### P0：安全、数据一致性、恢复能力

1. 稳定测试环境：FakeLLM fixture、环境隔离、Docker 条件 skip/runner。
2. provider-neutral message/block 和 adapter 边界；ExecutionScope、预算、取消。
3. ASK `ApprovalBroker` 真闭环；配置真正进入 policy。
4. Windows/POSIX/symlink 路径防护；local shell 明确非 sandbox 并默认保守。
5. transcript/artifact/hook 日志统一脱敏。
6. file `ChangeSet`、diff、commit/rollback 和原子多文件写。
7. session checkpoint/restart/resume；schema version/migration。
8. task CAS claim/lease；background durable state/cancel/reconcile。
9. 修复 fallback model 真正切换 request，所有恢复有总预算。

### P1：补齐当前部分实现能力

1. tool JSON Schema、effect metadata、只读并发与输出 artifact 规范。
2. 六类 hooks 完整时序、配置加载与 subprocess executor。
3. todo 注入/查看/按 agent 隔离。
4. token-aware compaction、message invariant、summary failure fallback。
5. memory catalog/selection/pending approval/extraction/consolidation/rollback。
6. ContextSource section/priority/trust/budget。
7. task DAG cycle/完整状态机；background tail/cancel/restart。
8. repo map 缓存、gitignore、最近访问排序。

### P2：扩展能力

1. s07 skill catalog 与安全按需加载。
2. s06 只读 subagent，再开放受事务控制的写型 subagent。
3. s14 durable cron + FakeClock。
4. s19 stdio MCP、原子 tool publish、MCP policy；HTTP transport 后置。
5. s18 WorktreeEnvironment、task binding、reconcile、安全 cleanup。

### P3：多 Agent 与自治能力

1. reliable mailbox 和 Agent Team supervisor。
2. plan/shutdown/team handoff protocols。
3. write-capable team + worktree isolation/merge review。
4. autonomous worker、atomic auto-claim、heartbeat、硬预算、pause/cancel。
5. s20 factory/config/health/feature-gate 综合验收。

## 6. 分阶段实施计划

每个阶段都必须从上一个已验收阶段开始；每阶段一个独立提交序列，feature 默认关闭或保持兼容默认值。回滚优先 `git revert <phase commits>`；涉及数据格式时先自动备份并保留向后读取器，禁止靠删除 `.harness/` 回滚。

### Phase 0：确定性基线与兼容门禁

- **范围**：固定测试 provider/环境；标记 Docker 条件；记录公开 API 和 transcript fixture；不加新能力。
- **独立运行**：现有 FakeLLM 单 Agent CLI 和 14 工具保持可用。
- **测试**：当前全部非 Docker 测试；新增 provider test-isolation regression。
- **回滚**：仅测试 fixture/CI 配置变更，可直接 revert；无数据迁移。
- **验收命令**：

```bash
HARNESS_PROVIDER=fake python3 -m pytest -q -m 'not docker'
python3 -m ruff check code_agent_harness tests
python3 -m mypy code_agent_harness
```

- **退出标准**：非 Docker suite 全绿，不再因测试顺序创建 AnthropicClient；记录 Docker runner 前置条件。

### Phase 1：Provider-neutral Runtime 与有界恢复

- **范围**：内部 content blocks、Anthropic/OpenAI adapter contract、request factory、ExecutionScope、cancel、turn/tool/deadline budget、fallback 真切换。
- **独立运行**：只启用 Fake/Anthropic 的现有功能；OpenAI 可在本阶段实现 adapter，但不要求真实 API。
- **测试**：旧 loop/Anthropic tests 兼容；新增 adapter round-trip、budget/cancel/fallback。
- **回滚**：保留旧 Message reader/一次性 compatibility adapter 一个版本；checkpoint schema 仍 v1；revert 不影响现有 transcript。
- **验收命令**：

```bash
HARNESS_PROVIDER=fake python3 -m pytest -q \
  tests/test_loop.py tests/test_loop_integration.py tests/test_error_recovery.py tests/test_llm_adapters.py
python3 -m mypy code_agent_harness
```

- **退出标准**：core runtime 无 provider raw block；FakeLLM 所有路径确定性通过。

### Phase 2：权限、ASK、路径、Shell 与脱敏

- **范围**：ApprovalBroker/CLI UI；配置接线；跨平台路径/symlink；local/Docker profile；redactor 覆盖 transcript/artifact/hook/MCP payload。
- **独立运行**：非交互默认 deny；用户可只用文件工具运行；Docker 仍为可选。
- **测试**：现有 permissions 全部通过；新增 `tests/security/` negative cases 和 approval replay。
- **回滚**：新 policy 配置带兼容默认迁移，但不允许回滚到安全性更弱的默认；代码可 revert，已有批准 cache 可直接失效而非迁移。
- **验收命令**：

```bash
python3 -m pytest -q tests/test_permissions.py tests/test_permissions_extended.py tests/security
printf 'n\n/exit\n' | HARNESS_PROVIDER=fake python3 -m code_agent_harness
```

- **退出标准**：ASK 有 TTY 闭环、CI fail closed；Windows/POSIX 负测全绿；secret 不落盘。

### Phase 3：ChangeSet、Rollback、Checkpoint、Resume 与 Durable State

- **范围**：文件事务；session checkpoint；store schema version/lock；task CAS lease；background store/cancel/reconcile。
- **独立运行**：高级 feature 关闭时仍是单 Agent CLI，但可 `/resume` 和 rollback。
- **测试**：多文件失败回滚、checkpoint restart、task race、background orphan reconcile。
- **回滚**：所有 store migration 先写 `.bak`/新版本并保留 v1 reader；feature flag 可关闭 resume/durable jobs；worktree 尚未引入。
- **验收命令**：

```bash
python3 -m pytest -q tests/test_transactions.py tests/test_tasks.py tests/test_background.py
python3 -m pytest -q tests/integration/test_session_resume.py
```

- **退出标准**：写失败不留半成品；重启恢复消息/状态；task 不双 claim；job 不假 running。

### Phase 4：完成现有 P1 能力

- **范围**：tool schema/effect；hooks 六事件；todo；ContextSource；token compaction；repo map；完整 memory；task/background API。
- **独立运行**：仍无需 subagent/MCP/cron/team；现有单 Agent 能获得完整 P1 能力。
- **测试**：每个模块独立单测；30 轮 FakeLLM compaction；跨 session memory 候选批准。
- **回滚**：各 context source 可单独 feature-off；memory 记录版本化；新 tool metadata 有默认兼容值。
- **验收命令**：

```bash
HARNESS_PROVIDER=fake python3 -m pytest -q -m 'not docker'
python3 -m ruff check code_agent_harness tests
python3 -m mypy code_agent_harness
```

- **退出标准**：s01～s05、s08～s13 达到规格；最小 CLI 无高级依赖仍全绿。

### Phase 5：Skill Loading 与 Subagent

- **范围**：skill registry/load tool；AgentFactory/Supervisor；先只读 subagent，写能力需 ChangeSet 且默认关闭。
- **独立运行**：`agents.enabled=false` 时零行为变化；skill 可单独启用。
- **测试**：skill traversal/prompt injection；subagent scope/depth/cancel/budget/summary；父子 transcript 关联。
- **回滚**：删除/关闭 feature 不改变主 session schema；子运行只产生可孤立清理的 checkpoint/artifact；未 commit ChangeSet 自动 rollback。
- **验收命令**：

```bash
python3 -m pytest -q tests/test_skills.py tests/test_subagents.py
python3 -m pytest -q tests/integration/test_subagent_flow.py
```

- **退出标准**：子 Agent 不能递归 spawn/扩大权限；父取消能停止；未加载 skill 正文不进 prompt。

### Phase 6：Durable Cron

- **范围**：cron parser、Schedule/Trigger store、FakeClock、service runner、misfire/idempotency。
- **独立运行**：scheduler 是显式 service/feature，普通 CLI 不启动 daemon。
- **测试**：语法/DST/fake tick/restart/no duplicate/cancel/budget。
- **回滚**：`scheduler.enabled=false` 停止新 trigger；保留 schedule 数据；schema migration 可降级读取；不删除用户 schedule。
- **验收命令**：

```bash
python3 -m pytest -q tests/test_cron_parser.py tests/test_scheduler.py
python3 -m pytest -q tests/integration/test_scheduler_restart.py
```

- **退出标准**：无真实 sleep；同一 fire 跨重启至多执行一次；所有 run 有 budget。

### Phase 7：真实 MCP Stdio 闭环

- **范围**：MCP manager/stdio transport、server config、atomic tool registry generation、disconnect/reconnect、MCPPolicy；HTTP/OAuth 非本阶段强制项。
- **独立运行**：无 MCP 配置时行为不变；mock server 仍用于单测。
- **测试**：fake stdio server、crash/timeout/name/schema、destructive approval、disconnect cleanup。
- **回滚**：关闭 server/feature 后撤销整个 registry generation；不修改 builtin registry；配置可保留。
- **验收命令**：

```bash
python3 -m pytest -q tests/test_mcp_adapter.py tests/test_mcp_policy.py
python3 -m pytest -q tests/integration/test_mcp_stdio.py
```

- **退出标准**：CLI 和 LLM connect 走同一路径；外部 tool 不绕过 dispatcher/policy/redaction。

### Phase 8：Worktree Isolation

- **范围**：Git argv runner、WorktreeStore/Manager/Environment、task binding、dirty/commit 检查、startup reconcile。
- **独立运行**：单 Agent main workspace 默认不变；worktree feature 仅在 Git repo 启用。
- **测试**：mock Git 单测；临时真实 repo integration；dirty/失败补偿/crash reconcile。
- **回滚**：先将 active worktree 标 `kept`，禁止自动删除；revert manager 代码但保留 branch/目录/registry 供人工处理。
- **验收命令**：

```bash
python3 -m pytest -q tests/test_worktree.py
python3 -m pytest -q tests/integration/test_worktree_lifecycle.py
```

- **退出标准**：dirty/未合并内容默认不删；崩溃后可对账；任务 cwd 不串到主 workspace。

### Phase 9：Agent Team 与 Team Protocol

- **范围**：reliable mailbox、coordinator/member lifecycle、plan approval、shutdown handshake、worktree-bound writers。
- **独立运行**：`teams.enabled=false` 保持单/子 Agent；只读 team 可不创建 worktree，写 team 必须创建。
- **测试**：mailbox ack/idempotency/restart；protocol mismatch/timeout；成员 crash/cancel；两 worktree 隔离。
- **回滚**：停止接收新成员，发送 shutdown，未响应成员强制 cancel；active worktree 全部 `kept`；mailbox 不删除。
- **验收命令**：

```bash
python3 -m pytest -q tests/test_team_mailbox.py tests/test_team_protocols.py
python3 -m pytest -q tests/integration/test_multi_agent_isolation.py
```

- **退出标准**：消息不丢、协议可恢复、写入隔离、task 只有一个 owner。

### Phase 10：Autonomous Agent 与 s20 综合验收

- **范围**：idle/auto-claim、heartbeat、hard budgets、pause/cancel/circuit breaker；HarnessFactory/feature health；完整验收矩阵。
- **独立运行**：autonomy 默认关闭；单 Agent、subagent、team、scheduler 都可独立运行。
- **测试**：FakeClock/FakeLLM 无任务、抢占、预算耗尽、失败退避、重启、人工暂停；全门禁。
- **回滚**：先设置 global pause/kill switch，停止新 claim，取消 active scope，保留 task/worktree/checkpoint；feature flag 关闭后回到 Phase 9。
- **验收命令**：见第 8 节完整矩阵。
- **退出标准**：s01～s20 规格全满足；不存在无限 loop、共享主工作区并发写或外部工具越权。

## 7. 风险登记与责任模块

| 风险 | 严重度 | Owner 模块 | 关闭风险的阶段 | 未关闭前限制 |
|---|---:|---|---|---|
| ASK 无批准入口 | Critical | permissions + CLI | Phase 2 | ASK 等价 deny |
| local shell 非 sandbox | Critical | environment + permissions | Phase 2 | 仅可信仓库，Docker 优先 |
| Windows/POSIX traversal | Critical | path policy/environment | Phase 2 | 不宣称跨平台路径安全 |
| 无 rollback | Critical | environment/persistence | Phase 3 | 写操作需 Git/人工恢复 |
| transcript secret 泄露 | Critical | persistence/logging | Phase 2 | 不记录真实秘密任务 |
| provider 格式泄漏 | High | llm/runtime | Phase 1 | 不增加第二套核心 loop |
| background daemon 丢状态 | High | background | Phase 3 | CLI 退出前等待/人工检查 |
| memory pollution | High | memory/context | Phase 4 | memory 只读/人工编辑 |
| task 双 claim | High | tasks/persistence | Phase 3 | 不做并发 worker |
| MCP 越权 | Critical | mcp/permissions | Phase 7 | 只用 mock，不接真实 server |
| worktree 泄漏/误删 | Critical | environment/persistence | Phase 8 | 不启用写型 team |
| 多 Agent 写冲突 | Critical | teams/tasks/worktree | Phase 9 | subagent 默认只读/串行 |
| autonomy 无限循环 | Critical | teams/runtime/scheduler | Phase 10 | autonomy 不存在/默认关闭 |

## 8. 最终验收矩阵

### 8.1 必跑质量门禁

```bash
python3 -m pytest -q
python3 -m ruff check code_agent_harness tests
python3 -m mypy code_agent_harness
```

### 8.2 CLI Smoke

```bash
printf '/tools\n/status\n/tasks\n/jobs\n/mcp\n/exit\n' \
  | HARNESS_PROVIDER=fake python3 -m code_agent_harness
```

验收：退出码 0；无真实 API；输出 session/transcript；Environment 正常 close；无残留 job/worker。

### 8.3 FakeLLM Integration

```bash
HARNESS_PROVIDER=fake python3 -m pytest -q \
  tests/test_loop.py \
  tests/test_loop_integration.py \
  tests/test_integration_scenarios.py \
  tests/integration/test_subagent_flow.py
```

验收：多轮 tool loop、错误恢复、subagent、最终回答均由脚本化响应验证；测试顺序不改变 provider。

### 8.4 Security Negative Tests

```bash
python3 -m pytest -q \
  tests/test_permissions.py \
  tests/test_permissions_extended.py \
  tests/security
```

验收：path/symlink/shell/approval replay/transcript secret/MCP destructive 均 fail closed 且无副作用。

### 8.5 Restart/Resume

```bash
python3 -m pytest -q tests/integration/test_session_resume.py
python3 -m pytest -q tests/integration/test_scheduler_restart.py
```

验收：checkpoint 恢复 provider-neutral messages；已成功工具不重放；cron fire 不重复；orphan job 可对账。

### 8.6 Multi-Agent Isolation

```bash
python3 -m pytest -q tests/integration/test_multi_agent_isolation.py
python3 -m pytest -q tests/integration/test_worktree_lifecycle.py
```

验收：两个 FakeLLM worker 只能 claim 各自任务/工作区；主工作区不被直接并发写；dirty worktree 保留；停止后无活动线程/lease。

### 8.7 条件集成

```bash
python3 -m pytest -q -m docker
python3 -m pytest -q tests/integration/test_mcp_stdio.py
```

Docker 门禁只在有 daemon 权限的 runner 执行；真实 LLM smoke 只能作为带密钥的非阻塞/手工任务，永远不是核心单元测试依赖。

## 9. 变更建议摘要

1. 不按 s01～s20 建目录或类；按 runtime/tool/policy/context/persistence 等职责实现，由本文件维护能力编号映射。
2. 第一批代码改动不是 subagent/team，而是 provider-neutral model、测试隔离、ASK、安全路径、redaction、rollback/resume。
3. 高级能力全部 feature-gated，默认保持当前单 Agent CLI；每个 feature 必须能独立关闭和回滚。
4. 使用父教程的行为和失败教训，不复制其全局变量、单文件累加、provider dict、import-time daemon、read-and-unlink mailbox 或字符串权限判断。
5. 每阶段先写 FakeLLM/FakeClock/FakeEnvironment contract tests，再接 CLI；真实 Anthropic/OpenAI/Docker/MCP 只做条件集成。
