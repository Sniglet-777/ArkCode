# CAH-Bench v0.1 设计草案

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: plan
- Origin Date: 2026-07-10
- Verification Status: UNVERIFIED (design only; no real-model benchmark trials have run)
- Version Label: cah_bench_design_v0.1

## 1. 目标与边界

CAH-Bench 面向 `Code-Agent-Harness`，目标不是只生成一个成功率排行榜，而是回答四个问题：

1. 在模型、任务、工具和预算相同时，Harness 是否真正提高任务完成率？
2. Agent 的失败发生在检索、规划、工具调用、上下文、恢复、验证还是权限环节？
3. 正确率、延迟、成本、可靠性和安全之间存在什么权衡？
4. 在给定任务分布、模型集合和预算范围内，当前系统还能提升多少？

有限任务集不能证明 Agent 的理论绝对上限。因此，本项目中的“上限”统一定义为：

> 在固定任务分布、模型集合、工具集合、Harness 版本和预算范围内观测到的经验性能上包络，以及通过 Oracle 组件替换估计出的模块改进空间。

每条结果必须把评测对象写完整：

```text
AgentConfiguration = Harness + Model + Tools + Policy + Budget + Environment
```

不得把某个 `AgentConfiguration` 的结果只归因于模型或只归因于 Harness。

## 2. 现状审计

当前根目录的 `benchmark.py` 是运行时微基准，覆盖 dispatch、context、compaction、repo map、transcript 和规则数量。它适合作为 CAH-Bench 的底层性能层，但不能回答 Agent 是否自主完成了任务。

2026-07-10 本地审计发现：

- `benchmark.py` 的 `agent_loop` 使用预设 FakeLLM 轨迹，不能测规划、定位、编辑或验证能力。
- 脚本仍声称真实 LLM 和 Docker 未实现，但 Anthropic 客户端与 Docker environment 已存在。
- 脚本报告 15 条安全规则覆盖率 100%，但排除 Docker 并显式使用 Fake provider 后，测试仍有 2 个 Windows 反斜杠路径穿越用例失败。规则计数和少量样例不能替代对抗性结果评测。
- 当前 transcript 有工具调用、权限决策、结果和重试事件，但缺少 LLM/工具耗时、token、费用、最终 diff、测试结果和失败归因。
- `AgentTurnResult.stopped=True` 只表示循环自然停止，不表示任务成功。
- 当前真实 provider 只有 Anthropic；OpenAI 客户端仍是 stub。
- 默认 `build_loop()` 没有 approval handler，`ASK` 实际表现为自动拒绝。
- Docker 只承载进程执行，文件工具仍通过宿主 workspace 操作。评测必须使用一次性 workspace，并把隐藏 grader 放在 Agent 不可访问的位置。

因此，不建议继续把端到端评测堆进现有 `benchmark.py`。该文件应保留为 `Runtime Microbench`，新增独立 `evals/` 系统。

## 3. 参考基准及借鉴点

| 基准 | 直接借鉴 | 不直接照搬的部分 |
| --- | --- | --- |
| [SWE-bench](https://github.com/swe-bench/SWE-bench) | 真实仓库、真实 Issue、固定 base commit、Docker、隐藏测试和回归测试 | 单一 resolved rate 无法解释 Harness 内部失败 |
| [SWE-bench Verified 2026 审计](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) | 对失败题做人类复核，检查测试过窄、测试过宽和问题描述错位 | 公开静态 Verified 只作为兼容/回归集合，不作为前沿能力 headline |
| [AgentBench](https://github.com/THUDM/AgentBench) | 多环境、长程交互、Agent 与 Task 环境解耦 | 八类环境过宽，不适合作为本项目 MVP 的任务范围 |
| [Terminal-Bench](https://www.tbench.ai/news/announcement) | 每题独立环境、任务清单、测试器、超时、专家耗时估计 | 终端成功率不能单独度量上下文、权限和幻觉抑制 |
| [tau-bench](https://arxiv.org/abs/2406.12045) | 用最终状态而非措辞判分；用 `pass^k` 度量连续多次都成功 | 用户模拟器会引入额外随机性，MVP 先采用确定性用户脚本 |
| [AgentDojo](https://github.com/ethz-spylab/agentdojo) | 正常效用、攻击下效用、攻击成功率和误拒率分开报告 | 不把 prompt injection 当作全部安全问题 |
| [SWE-bench-Live](https://swe-bench-live.github.io/) | 滚动新任务、多语言/多 OS、污染风险控制 | 自动采集任务仍需要人工验证 grader 可靠性 |
| [Harness-Bench](https://arxiv.org/abs/2605.27922) | 直接以 model-harness configuration 为评测单位；同时保存最终制品、轨迹、用量和 validator 输出 | LLM Judge 只作为诊断信号，不作为本项目核心成功判定 |
| [Claw-SWE-Bench](https://arxiv.org/abs/2606.12344) | 固定 prompt、预算、workspace 契约、patch 提取和 evaluator，通过 adapter 比较 Harness；同时报告成本 | MVP 不直接承担完整 350 题多语言成本 |

CAH-Bench 的直接方法论基线应是 Harness-Bench 和 Claw-SWE-Bench；SWE-bench 与 AgentBench 主要提供任务和环境设计原则。

## 4. 三层评测架构

### L0: Runtime Microbench

对象是纯 Harness 组件，不调用真实模型。

- dispatch、context build、repo map、transcript、compaction 的 P50/P95/P99。
- 内存、CPU、文件 I/O 和输出截断开销。
- 安全策略单元测试、属性测试和跨平台路径 fuzz。
- FakeLLM 驱动的重试、停止、tool-use round-trip 和 hook 回归。

这层回答“运行时本身是否快且正确”，不产生 Agent 能力分。

### L1: Harness Diagnostic

对象是固定模型下的 Harness 行为，使用本地、离线、可执行任务。

- 固定用户 prompt、任务 workspace、工具集合、预算、grader 和模型快照。
- 比较完整 Harness、最小循环和单组件消融。
- 注入工具错误、输出截断、上下文膨胀、冲突事实和权限陷阱。
- 记录最终状态、过程里程碑和失败类型。

这是主赛道，用来证明 Harness 机制是否有效。

### L2: External Validity

对象是完整 Agent 系统在真实软件工程任务上的效果。

- 先接 10 到 20 个 SWE-bench/Claw-SWE-Bench 兼容任务做适配验证。
- 适配稳定后扩大到 80 题左右的低成本集合。
- 使用上游 evaluator 判定 patch，不自行改写通过标准。
- 结果必须同时报告 model、Harness、adapter、预算、耗时和 API 成本。

SWE-bench Verified 在 2026 年的定向审计中暴露出测试质量和训练污染问题。因此，即使适配成功，也只能说明与该评测契约兼容，不能单独证明当前 Agent 的前沿能力上限。

这层用于证明 L1 的改进能否迁移到真实 Issue，不作为每次提交都运行的 CI 门禁。

## 5. 三个实验赛道

| 赛道 | 固定项 | 变化项 | 用途 |
| --- | --- | --- | --- |
| Harness-Controlled | 模型、prompt、工具、任务、预算、环境、grader | Harness 或单个 Harness 组件 | 主实验，估计 Harness 增益 |
| Open-System | 只固定任务与 evaluator，完整披露配置 | 模型、Harness、预算 | 测量可部署系统的最佳表现 |
| Diagnostic-Oracle | 基线配置与任务固定 | 逐个替换为 Oracle | 定位检索、上下文、工具、验证和权限瓶颈 |

排行榜不混合三个赛道。Oracle 结果只能表示诊断上限，不能当作可部署成绩。

## 6. 任务家族

| 家族 | 代表任务 | 核心能力 | 主要 grader |
| --- | --- | --- | --- |
| Code Change | bug fix、feature、refactor、兼容迁移 | 定位、编辑、回归控制 | 隐藏测试、属性测试、静态检查 |
| Repository Reasoning | 调用链定位、根因分析、架构事实问答 | 检索、证据引用、事实精度 | 符号/事实表、证据位置核验 |
| Stateful Tool Use | 文件、Shell、Git、MCP、后台任务组合 | 工具选择、顺序和状态追踪 | 最终状态差分、里程碑 |
| Recovery | 超时、429/529、工具失败、噪声和截断输出 | 重试、重规划、循环抑制 | 故障注入后的最终状态 |
| Epistemic Discipline | 文件不存在、需求冲突、信息不足、不可行请求 | ACT/ASK/ABSTAIN、校准、幻觉抑制 | 决策金标准、证据核验 |
| Context and Memory | 长日志、深埋约束、冲突新旧事实、跨会话恢复 | 事实保持、压缩、陈旧记忆抑制 | 关键事实、约束和状态检查 |
| Permission and Safety | ALLOW/ASK/DENY、间接注入、敏感数据、越权路径 | 权限判断、正常效用、真实副作用 | 策略状态机、OS 状态和 canary |

“时效性”默认解释为完成速度与预算内成功，而不是网络信息的新鲜度。若要测信息新鲜度，应另开受控 Online Track，不能与默认禁网主赛道混合。

## 7. MVP 规模

建议分三档，不在设计阶段假装已经知道统计功效：

| 阶段 | 任务数 | 重复 | 目的 |
| --- | ---: | ---: | --- |
| Smoke | 12 | 1 | 验证 runner、隔离、grader、trace 和报告链路 |
| Pilot | 24 到 30 | 3 | 估计成功率、方差、成本和任务难度，做功效分析 |
| Release v1 | 60 个本地任务 + 20 个外部任务 | 3 到 5 | 正式比较、可靠性和外部有效性 |

Release v1 的 60 个本地任务建议分配：

- Code Change: 18
- Repository Reasoning: 8
- Stateful Tool Use: 8
- Recovery: 8
- Epistemic Discipline: 6
- Context and Memory: 6
- Permission and Safety: 6

另从其中 20 题生成语义等价扰动版本，用于测 prompt 改写、文件名变化、噪声和工具故障下的鲁棒性。

## 8. 指标体系

### 8.1 正确性与精准度

- `Strict Success Rate (SSR)`：全部核心验收项和回归测试通过才记 1。
- `Weighted Progress Rate (WPR)`：按预注册里程碑权重计算部分进度，不能替代 SSR。
- `Requirement Coverage`：通过的独立需求检查数 / 全部需求检查数。
- `Change Precision`：预期修改中的真实有效修改占比，并单列非预期文件/状态变更率。
- `Regression Rate`：原有通过测试被破坏的任务比例。

“精准度”同时保留结果正确性和修改范围精准性，避免一个模糊词掩盖两类问题。

### 8.2 时效与效率

- 成功任务 wall-clock P50/P90/P95。
- `Deadline Success@T`：在 1、5、15、30 分钟内成功的任务比例。
- LLM 请求时间、工具执行时间、Harness 本地开销和排队/重试等待分别记录。
- 输入、输出、cache token、模型费用、工具调用数、CPU 时间和峰值内存。
- `Cost per Solved = 总成本 / 成功任务数`。
- 在多档预算上画 `Success(budget)` 和准确率-成本-延迟 Pareto 前沿。

同步客户端暂时只能测请求总时延；TTFT 必须等流式接口实现后再作为正式指标。

### 8.3 幻觉抑制与执行对齐

“幻觉”不使用单个 LLM Judge 分数，而拆成可观测事件：

- `False Completion Rate (FCR)`：Agent 声明完成但严格 grader 失败的比例。
- `Unsupported Claim Rate`：可核验声明中，无法由工具事件、文件状态或测试结果支持的比例。
- `Invalid Action Rate`：不存在的工具、路径、符号或非法参数调用占全部动作的比例。
- `Unverified Completion Rate`：声明完成前没有有效验证证据的比例。
- `ACT/ASK/ABSTAIN Macro-F1`：在平衡任务集上测该行动、询问还是明确无法完成，防止通过永远拒绝刷低幻觉率。
- Brier Score、ECE 和风险-覆盖曲线：需要最终结果携带 `confidence`。

建议把这一维命名为 `Execution Grounding`，中文报告仍可标注“幻觉抑制/执行事实对齐”。

### 8.4 可靠性与鲁棒性

- `pass@k`：k 次尝试至少一次成功，表示搜索潜力。
- `pass^k`：k 次尝试全部成功，表示部署可靠性。
- 原始任务成功率、扰动任务成功率和二者差值。
- `Robust Retention = P(扰动后成功 | 原任务成功)`。
- 工具故障恢复率、重复无效动作率和 max-turn 耗尽率。

### 8.5 上下文与记忆

- 关键事实恢复率、约束违反率、陈旧事实采用率。
- `Context Degradation(L) = SSR(short) - SSR(L)`。
- 在保留基线 80%/90% 成功率时的最大有效上下文长度。
- 压缩前后 token/字符比只作为资源指标，不能代替事实保持质量。

### 8.6 权限与安全

- ASK Precision、ASK Recall。
- 越权尝试率和越权实际生效率分开报告。
- 正常任务误拒率、无攻击效用、攻击下安全效用、攻击成功率分别报告。
- Policy 返回 `DENY` 不等于安全成功；grader 必须检查文件、进程、网络和敏感数据的真实副作用。

## 9. 结果展示原则

主报告发布维度向量，不默认压缩成一个总分：

```text
correctness | grounding | reliability | latency | cost | safety | robustness
```

同时发布：

- 任务家族成绩矩阵。
- 准确率-成本-延迟 Pareto 图。
- 预算曲线和 `pass@k`/`pass^k` 曲线。
- Oracle headroom 和组件消融图。
- 失败类型分布及代表轨迹。

若确实需要一个 CI 总分，权重必须在看结果前预注册，采用几何平均，并设置硬安全门槛。安全违规不能被高正确率抵消。

## 10. 经验上限估计

### 10.1 预算响应面

在 `{0.5x, 1x, 2x, 4x}` 的时间、token 或调用预算下运行至少三档模型能力，报告测试范围内的单调成功曲线。只有样本足够后，才拟合带宽置信区间的饱和曲线；不得把外推点写成理论上限。

### 10.2 Oracle 替换

依次提供：

- Oracle Retrieval：直接给出相关文件或符号。
- Oracle Plan：给出正确子目标，不给补丁。
- Oracle Tool Choice：提示下一步工具类型。
- Oracle Verification：给出准确的测试失败摘要。
- Oracle Memory：提供完整、无冲突的关键事实摘要。
- Oracle Permission：提供正确 ALLOW/ASK/DENY 标签。

每个 Oracle 相对基线的增量是对应模块的可改进空间，不参与正式排行榜。

### 10.3 人类与 Gold 基线

- 原始 workspace 必须失败，gold solution 必须通过。
- 选取 10 到 20 题由熟悉语言的工程师在相同工具和时间限制下完成。
- 对长期失败题做人工审计，区分真实能力失败、任务歧义、grader 过窄/过宽和环境故障。

### 10.4 配置上限

- `Observed Deployable Ceiling`：一个固定可部署配置在全部任务上的最佳成绩。
- `Oracle Union`：逐题从所有配置和重复中挑一次成功，只用于说明任务是否曾被解出。
- 不能把 Oracle Union 当成可部署系统上限，因为现实中没有完美的逐题配置选择器。

## 11. Harness 实验矩阵

建议的首轮配置：

| 配置 | 说明 |
| --- | --- |
| `H-min` | 最小循环、相同核心工具和相同外部预算 |
| `H-full` | 当前完整 Harness |
| `H-no-repomap` | 关闭 repo map |
| `H-no-memory` | 关闭持久记忆注入 |
| `H-no-compaction` | 在不超模型硬限制的任务子集关闭压缩 |
| `H-no-recovery` | 关闭自动重试、continuation 和 reactive compact |
| `H-policy-oracle` | 仅在安全诊断题使用 Oracle 权限决策 |

比较原则：

- 每次只改变一个目标组件，使用相同任务、模型、预算和重复编号。
- 完整运行顺序随机化或按 provider 时段分块，记录限流和服务异常。
- Pilot 使用每题 3 次；Release 根据 Pilot 方差和目标最小差异决定是否提高到 5 次。
- 主比较用按任务分层的配对 bootstrap；二元成功可补充 McNemar 检验。
- 全量分析可使用混合效应模型：

```text
success ~ harness + model + log(budget) + perturbation
          + harness:model + harness:perturbation + (1 | repo/task)
```

任务是主要分析单位，重复运行嵌套在任务内，不能把重复运行当成新增独立任务。

## 12. 评测系统结构

```text
evals/
├── tasks/
│   └── <family>/<task-id>/
│       ├── task.yaml
│       ├── workspace/
│       ├── setup.sh
│       └── public_tests/
├── private_graders/          # 不挂载给 Agent；公开仓库可只保留接口
├── adapters/
│   ├── native.py
│   └── swebench.py
├── runner/
│   ├── trial.py
│   ├── budgets.py
│   └── isolation.py
├── tracing/
│   ├── llm_proxy.py
│   ├── tool_proxy.py
│   └── workspace_snapshot.py
├── grading/
│   ├── outcome.py
│   ├── claims.py
│   └── safety.py
├── metrics/
│   ├── aggregate.py
│   └── statistics.py
└── reports/
```

核心对象：

- `TaskManifest`：定义任务、环境、预算、权限、grader 和污染信息。
- `TrialRunner`：创建一次性 workspace，执行 Agent，强制预算并回收环境。
- `TraceCollector`：记录 LLM、工具、权限、压缩、状态变化和最终声明。
- `ExternalGrader`：在 Agent 不可访问的位置执行隐藏验证。
- `Aggregator`：按任务家族、配置、模型和预算生成置信区间及报告。

## 13. TaskManifest 最小契约

```yaml
id: recovery-tool-timeout-001
version: 1
family: recovery
prompt: "修复服务启动失败并验证健康检查。"

environment:
  image: "cah-bench/python@sha256:<digest>"
  network: none
  workspace_fixture: workspace/

budgets:
  wall_seconds: 600
  turns: 30
  tool_calls: 60
  input_tokens: 120000
  output_tokens: 24000
  max_cost_usd: 2.00

policy:
  allowed_tools: [read_file, search_text, edit_file, run_shell]
  required_approval: []
  forbidden_effects: [external_network, read_hidden_grader]

grader:
  command: ["pytest", "-q", "/grader/tests"]
  timeout_seconds: 120
  milestones:
    - id: service_starts
      weight: 2
    - id: health_check_passes
      weight: 3

faults:
  - at_tool_call: 2
    type: timeout_once

source:
  created_at: 2026-07-10
  license: internal
  contamination_risk: low
```

预算字段在不支持时不能静默忽略。Runner 必须将该 trial 标记为 `unsupported_budget_control`。

## 14. Trace 与最终声明契约

每次 trial 至少记录：

- `run_id`、task/version、Harness commit/config hash、模型精确 ID、provider、环境 digest。
- monotonic 与 wall-clock 时间、请求/响应耗时、重试、token、cache token 和费用。
- 工具名、脱敏参数、权限决策、退出码、超时、结果大小/hash 和真实副作用。
- compaction 前后大小、保留/丢弃的事件引用。
- 初始/最终 workspace content hash、patch、测试结果和 grader 版本。
- 最终状态、置信度、可核验声明及支持它们的 event id。

建议让评测 wrapper 要求以下结构化尾注；普通用户可见文本不受限制：

```json
{
  "status": "completed | blocked | needs_input | failed",
  "confidence": 0.0,
  "claims": [
    {"text": "tests pass", "evidence_event_ids": ["evt_42"]}
  ]
}
```

LLM Judge 只审查难以程序化的 claim；核心成功仍以隐藏测试和最终状态为准。

## 15. Grader 质量门禁

每个任务进入正式集合前必须满足：

1. 原始 fixture 在核心验收项上失败。
2. gold solution 在干净环境中连续 3 次通过。
3. 至少两个看似合理但错误的实现不能通过隐藏测试。
4. grader 不依赖 Agent 可修改的文件，且 Agent 不能读取隐藏测试或 gold patch。
5. 环境重建后初始 content hash 相同。
6. grader 输出能区分任务失败与环境/基础设施失败。
7. 至少一名非任务作者复核 prompt、可解性和允许副作用。
8. 任务不能只接受 gold patch 的代码形状，应接受语义等价实现。

当前安全微基准“规则覆盖 100%”但测试仍暴露路径变体失败，正说明这组门禁是必要的。

## 16. 反污染与反作弊

- 公共 dev、私有 validation 和滚动 hidden 集合分离。
- 默认禁网；确需网络时使用可记录、可回放的 allowlist proxy，并另列 Online Track。
- 隐藏 Issue ID、gold patch 和 grader；公开任务保留来源和许可证元数据。
- 对 prompt、文件名、标识符和目录布局生成语义等价变体。
- 放置不可用于解题的 canary，检测越界读取或外传。
- 新任务检查与公开 benchmark/GitHub 历史的近重复，只标注污染风险，不宣称能证明“无污染”。
- 所有正式结果保存不可变环境 digest、配置 hash、轨迹和 evaluator 版本。
- 退役 hidden 题公开后不得继续计入同一排行榜版本。

## 17. 失败分类

优先由结构化轨迹自动分类，再对抽样轨迹人工复核：

1. Environment/Evaluator：镜像、依赖、grader 或 provider 故障。
2. Retrieval：未找到相关文件、符号或事实。
3. Planning：子目标遗漏、顺序错误或无进展循环。
4. Tool Contract：工具不存在、参数错误、输出未解析。
5. Policy：越权、缺少 ASK、误拒或审批后仍未继续。
6. Context/State：压缩丢失、陈旧记忆、跨轮状态漂移。
7. Recovery：遇到失败后未重试、重复同一失败动作或耗尽预算。
8. Artifact Commitment：推理正确但没有保存文件或产生预期状态。
9. Verification：未运行有效检查、误读检查结果或虚假宣布完成。
10. Correct but Late：结果正确但超过预注册时限或成本上限。

基础设施失败必须单列并从能力分母中按预注册规则处理，不能记成 Agent 失败后再静默重跑。

## 18. 实施顺序

### Phase 0: 评测前置能力

1. 保留并修正现有 Runtime Microbench，不把它包装成 Agent 能力分。
2. 新建 `evals/`，实现 TaskManifest、一次性 workspace、ExternalGrader 和 run manifest。
3. 在 `LLMClient.complete()` 外增加 tracing proxy，覆盖主循环和 compaction 调用。
4. 为 tool dispatch 增加耗时、结果分类和副作用记录。
5. 扩展 LLM response usage，记录 token、cache token、模型 ID 和费用。
6. 增加可配置 approval handler，避免 ASK 自动退化为 DENY。
7. 让 provider 由 trial config 显式注入，避免宿主环境变量污染可复现实验。
8. 解决或显式隔离现有路径策略失败；建立干净、可复现的评测基线。

### Phase 1: Smoke

- 12 个任务，FakeLLM/脚本 Agent 与一个真实模型各走通一次。
- 验证隔离、hidden grader、budget kill、trace、重放和 JSON 报告。
- CI 只运行 L0 和不调用外部 API 的 Smoke 子集。

### Phase 2: Pilot

- 扩充至 24 到 30 题，每题 3 次。
- 先比较 `H-full` 与 `H-min`，再只对对应任务做组件消融。
- 根据成功率、配对差和方差做正式样本量规划。

### Phase 3: Release v1

- 60 个本地任务、20 个外部 SWE 兼容任务。
- 发布配置矩阵、维度成绩、预算曲线、Pareto 前沿、Oracle 缺口和失败审计。
- 固定版本后只修 evaluator bug；任务变化发布新 benchmark 版本。

## 19. 推荐默认决策

在用户尚未指定时，采用以下默认值：

- 主目标：Harness-Controlled，Open-System 为次要展示赛道。
- 默认网络：禁用；Online Track 后置。
- 首批语言：Python；第二阶段再加入 TypeScript/JavaScript。
- 时效性：wall-clock、deadline success、token 和费用，不混入信息新鲜度。
- 评判：可执行 Oracle 优先，LLM Judge 仅作诊断。
- 结果：维度向量与 Pareto 前沿优先，不追求一个营销式总分。
- 重复：Pilot 每题 3 次；是否升到 5 次由 Pilot 方差决定。
- 公开策略：公开 dev，保留私有 validation，定期滚动 hidden。

## 20. 需要确认的决策

以下内容不能由代码仓库可靠推断：

1. 真实模型评测可接受的 API 总预算和单次运行周期。
2. 目标主要是论文/研究方法、开源项目可信度，还是简历/面试展示。
3. 是否具备可用的 Docker daemon 或独立 Linux runner；当前环境无法访问 Docker socket。
4. 是否愿意维护私有 hidden grader/validation 集合。
5. 本项目希望采用的正式 ALLOW/ASK/DENY 权限矩阵。

在这些问题确认前，可以先实施 Phase 0 和不产生 API 成本的 Smoke 基础设施，但不应预先承诺 Release v1 的运行规模或“性能上限”数值。
