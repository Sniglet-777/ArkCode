# ArkCode 架构设计

## 1. 整体分层

ArkCode 将代码 Agent 运行时拆分为四个职责清晰的分层，核心编排层不直接耦合特定模型厂商协议或宿主机执行细节：

```mermaid
flowchart TB
    subgraph Entry["1. 交互入口"]
        CLI["CLI / REPL<br/>会话交互 · 斜杠命令 · 状态查看"]
    end

    subgraph Core["2. 编排与上下文层"]
        Loop["AgentLoop<br/>多轮调度 · 预算控制 · 协作式取消"]
        Session["AgentSession<br/>消息历史 · 会话状态"]
        Ctx["ContextManager<br/>AST RepoMap · 工作区记忆 · 四层压缩"]
        LLM["LLM Adapters<br/>Anthropic / OpenAI / Fake"]
    end

    subgraph Guard["3. 工具执行与安全门禁"]
        Disp["ToolDispatcher<br/>JSON Schema 校验 · 6 类生命周期 Hooks"]
        Policy["PolicyEngine & ApprovalBroker<br/>路径/命令策略 · 一次性审批凭据"]
    end

    subgraph Runtime["4. 执行环境与持久化层"]
        Env["Execution Environment<br/>Local / Docker 沙箱 / Git Worktree / MCP"]
        Store[("Durable Storage<br/>JSONL 脱敏轨迹 · Checkpoint · Task/Job")]
    end

    CLI <--> Loop
    Loop <--> Session
    Loop --> Ctx --> LLM --> Loop
    Loop --> Disp --> Policy --> Env
    Env --> Loop
    Loop -.-> Store
    Disp -.-> Store
```

## 2. 核心运行时与有界执行

- **编排与协议解耦**：`AgentLoop` 只负责多轮调度与状态流转；Provider 无关的消息块定义在 `llm/models.py`，Anthropic / OpenAI 的线协议映射隔离在各自 Adapter 中。
- **统一装配入口**：交互式 CLI 通过 `build_loop()` 与 `build_services()` 装配核心运行时；`HarnessFactory` 复用同一套构建逻辑并按需挂载可选服务。
- **执行作用域与协作式取消**：`ExecutionScope` 统一管理身份、能力上限、轮次/工具/超时预算与取消信号。`AgentLoop` 与 `ToolDispatcher` 共享 `HarnessServices` 持有的同一个 `BoundedExecutionManager`：触发协作式超时时将活跃调用标记为 `cancelling`、保留句柄追踪并丢弃迟到结果，健康检查与优雅关闭会如实暴露未退出调用并受并发上限约束。

## 3. 上下文组装与四层压缩管线

`ContextManager` 在每次模型请求前聚合四类上下文：会话历史、基于 Python `ast` 提取的仓库符号地图（RepoMap）、`.harness/memory.md` 中的工作区持久记忆，以及后台任务完成通知。

当上下文接近预算上限时，压缩管线按成本从低到高依次执行，并在每步强制校验 `tool_call` 与 `tool_result` 的成对不变量：

```mermaid
flowchart LR
    Raw["原始会话历史"] --> L1["L1 Tool Output Budget<br/>截断/落盘超大工具输出"]
    L1 --> L2["L2 Micro Compact<br/>历史工具结果替换为轻量占位"]
    L2 --> L3["L3 Snip Compact<br/>按预算裁剪早期轮次"]
    L3 --> L4["L4 LLM Summary<br/>超预算时触发模型摘要"]
    L4 --> Check["成对不变量校验<br/>确保 tool_call / tool_result 完整"]
```

- **压缩效果**：在 [benchmark.py](../benchmark.py) 的固定合成长会话样本上，序列化消息体由 `601,240` 字节压缩至 `81,369` 字节（压缩比 **7.39:1**）。
- **记忆注入**：[test_memory_system.py](../tests/test_memory_system.py) 覆盖了工作区事实读取、审批流与系统提示词注入。

## 4. 持久化状态边界

所有状态落盘均遵循显式的一致性与恢复语义：

| 模块 | 持久化与一致性机制 |
| --- | --- |
| `JsonStore` | 原子替换（atomic replace）+ 进程/线程锁保护事务写入 |
| `Checkpoint` | 带 schema 版本号的 Provider 无关消息快照与活跃引用 |
| `Tasks` | 基于 `version`、`owner`、`lease` 的原子 CAS 认领段 |
| `Background Jobs` | 每次状态转换持久化，重启时对孤儿运行态任务自动对账 |
| `Scheduler` | 触发执行前先持久化确定性 `fire_id`，保证幂等不重发 |
| `Mailbox` | 消息在目标确认（ack）前不可变，读取操作永不删除消息 |
| `Worktree` | 持久化记录 `owner`、`task`、`branch` 与 `base_commit`，保留未清理分支 |

## 5. 特性组合与按需启用

`FeatureSet` 默认关闭高阶特性，并在构建运行时前校验依赖关系（无效组合直接快速失败）：

- **渐进式组合**：Teams 依赖 Agents 与 Worktrees；Autonomy 依赖 Teams 与 Worktrees。
- **显式步进**：Scheduler 与 Autonomy 仅暴露有限步的 `tick()` / `step()` 接口，模块导入与常规 REPL 不会隐式拉起后台常驻进程。
- **失败封闭（Fail-closed）**：进程/子进程/容器级硬终止执行器目前仅定义协议契约，未注册具体 Factory 适配器；需要硬超时强制终止的请求会直接拒绝，而非静默降级。
