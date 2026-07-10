# Code Agent Harness 能力审计

> 审计对象：`Code-Agent-Harness` 当前工作树
>
> 审计日期：2026-07-10
>
> 审计方法：以真实源码、工具注册表和测试为准；项目 README 与上级 `README.md` 仅用于声明/完整课程能力对照。未调用真实外部 LLM API，未修改运行时代码。

## 1. 结论摘要

当前项目是一个**可运行的单进程、单 Agent、CLI 型 Python coding-agent harness**。它能够使用 Anthropic Messages API 驱动多轮 tool-call loop，读取/搜索/精确编辑工作区文件，运行本地或 Docker shell，记录 JSONL transcript，并提供基础任务、后台命令、上下文压缩和 mock MCP 演示。

它还不是“完整 Claude Code”或生产级 Agent Runtime。最重要的限制是：

- OpenAI provider 未实现且未接入 CLI；真实 provider 只有 Anthropic。
- 权限的 `ASK` 没有 CLI 交互批准入口，实际会被拒绝；`harness.toml` 中的 permission/write 配置也没有接入策略。
- 默认 local shell 直接在宿主机以 `shell=True` 执行，规则检测不能构成沙箱；Docker 才提供进程级隔离。
- memory 只有文件读写类和 prompt 注入，Agent 没有 memory 工具，也没有选择、提取、合并流程。
- 没有 patch/diff 事务、自动备份或 rollback；编辑后失败不会恢复。
- 没有 subagent、skills、cron、team、协议、自治调度、worktree 隔离或真实 MCP transport。
- session 消息只在内存中，transcript 可审计但不能 resume/fork/replay。

因此，最准确的定位是：**教学/作品集级单 Agent coding harness，适合可信仓库中的受控代码操作和机制演示，不适合无人值守、高风险仓库或多 Agent 生产任务。**

## 2. 从用户输入到最终回答的真实调用链

### 2.1 组件组装

1. 命令入口由 `pyproject.toml:19-20` 指向 `code_agent_harness.cli:main`；`python -m code_agent_harness` 经 `code_agent_harness/__main__.py:1-3` 进入同一入口。
2. `cli.main()` 在 `code_agent_harness/cli.py:223-255` 启动 REPL。普通文本调用 `loop.run_turn()`；斜杠命令先由 `render_command()`（`cli.py:152-220`）本地处理，不经过 LLM。
3. `build_loop()`（`cli.py:102-149`）创建 `LLMClient`、Environment、`AgentSession`、`TranscriptStore`、`TaskStore`、`BackgroundJobManager`、MCP registry、14 个内置工具、hooks、`PolicyEngine`、`ToolDispatcher`、`ContextManager` 和 `AgentLoop`。
4. `AgentSession`（`runtime/session.py:9-12`）只有随机 session id 与内存消息列表，没有加载旧 session 的逻辑。

### 2.2 单次用户轮次

1. `AgentLoop.run_turn()`（`runtime/loop.py:75-87`）执行 `UserPromptSubmit` hooks，把用户消息追加到 session，并向 transcript 写入 `user_input`。
2. `continue_until_stop()`（`runtime/loop.py:89-243`）最多循环 `max_turns` 次。
3. 每次 LLM 调用前，`ContextManager.compact_messages()`（`context/manager.py:76-80`）进入 `CompactionPipeline.compact()`（`context/compaction.py:94-113`）。
4. `ContextManager.build_request()`（`context/manager.py:60-74`）读取 memory、实时重建 Python repo map、读取持久任务并消费后台通知，再由 `PromptBuilder.build()`（`context/prompt.py:4-24`）拼装 system prompt；随后 `HistoryProcessor.process()` 对旧长消息做字符截断。
5. `LLMClient.complete()` 接收 `LLMRequest`。真实 Anthropic 转换和调用在 `llm/anthropic_client.py:51-109,151-166`；`raw_content_blocks` 保留 Anthropic 的 `tool_use/tool_result` 结构。
6. 无 tool call 时，loop 执行 Stop hook 并返回最终文本（`runtime/loop.py:213-218`）。有 tool call 时，逐个调用 `ToolDispatcher.dispatch()`（`runtime/loop.py:220-240`），追加带原始 `tool_use_id` 的 tool result，然后再次请求 LLM。
7. dispatcher 的真实顺序是：查注册表 -> `PreToolUse` -> policy -> 可选 approval -> 工具执行 -> `PostToolUse` -> transcript（`tools/dispatcher.py:39-96`）。工具失败作为 `is_error` 结果返回模型，不会自动终止 loop。
8. `TranscriptStore.append()`（`persistence/transcript.py:18-34`）以追加方式写 `.harness/sessions/<session_id>.jsonl`。它记录事件，但不保存可直接恢复的完整 session 状态。

### 2.3 恢复与停止

- 429/529 使用指数退避重试：`runtime/errors.py:127-172`。
- prompt-too-long 会触发 reactive compaction 一次：`runtime/loop.py:146-152`。
- `max_tokens` 会先增大输出额度，再用 continuation prompt 续写：`runtime/loop.py:170-199`。
- 达到 `max_turns` 返回 `stopped=False`：`runtime/loop.py:243`。
- `fallback_model` 只在 `RecoveryState.record_529()` 中改变 `state.current_model`（`runtime/errors.py:80-88`）；loop 已闭包的 request/model 没有随之重建，因此**模型切换没有真正生效**。

## 3. 当前真实注册工具

注册表由 `register_builtin_tools()`（`tools/builtin/__init__.py:14-30`）一次性加入以下 14 个工具。

| 工具 | 状态 | 真实行为与边界 |
|---|---|---|
| `read_file` | 可用 | 读取 UTF-8 文本，可选字符 limit；工作区路径由 resolver 和 policy 双重约束。`tools/builtin/filesystem.py:8-21` |
| `write_file` | 可用但无回滚 | 覆盖写入并自动建父目录，不保留旧版本。`filesystem.py:24-37` |
| `edit_file` | 可用但能力窄 | 只把首个完全匹配的 `old_text` 替换为 `new_text`；不是 patch 引擎。`tools/builtin/edit.py:8-29` |
| `list_files` | 可用 | 递归列出全部文件，排除常见噪音目录；无 path/depth/分页参数。`filesystem.py:40-47`, `environment/local.py:47-59` |
| `search_text` | 可用 | Python 遍历 UTF-8 文件做**字面子串**搜索；不是 regex/rg，结果无数量上限。`tools/builtin/search.py:8-21`, `environment/local.py:61-80` |
| `run_shell` | 可用，有高风险边界 | `subprocess.run(..., shell=True)`，默认 120 秒，截断 stdout/stderr；local 模式不是 OS 沙箱。`tools/builtin/shell.py:8-25`, `environment/process.py:14-38` |
| `background_run` | 部分可用 | daemon thread 中调用同一 Environment 的同步进程执行；进程内 job 状态，不跨 CLI 重启。`tools/builtin/background.py:8-24`, `background/manager.py:21-36` |
| `background_check` | 部分可用 | 只返回状态和结果 artifact 路径，不直接返回输出；无 cancel、tail、wait。`background.py:27-46` |
| `todo_update` | 可用，session 内 | 替换内存 todo 列表，最多一个 `in_progress`；未注入 prompt、无 CLI 展示、重启丢失。`tools/builtin/todo.py:8-38` |
| `task_create` | 可用 | 任务以 JSON 持久化到 `.harness/tasks`，可声明依赖。`tools/builtin/task_state.py:9-30`, `tasks/store.py:11-27` |
| `task_list` | 可用 | 列出持久任务。`task_state.py:33-43` |
| `task_update` | 部分可用 | 校验状态和 `blocked_by`，但无删除、描述更新、循环依赖检查或 claim/并发控制。`task_state.py:46-65`, `tasks/graph.py:6-19` |
| `mcp_connect` | 仅 mock/接入不完整 | 只接受 `server=mock`。工具自身只注册 MCP client，**不会把发现的工具加入主 ToolRegistry**；只有 CLI `/mcp connect mock` 的额外代码会加入。`tools/builtin/mcp.py:10-27`, `cli.py:198-206` |
| `mcp_status` | 可用但仅演示 | 列出进程内已连接的 mock server。`tools/builtin/mcp.py:30-39` |

没有注册 `memory_read/memory_write`、patch/rollback、专用 test、git、subagent、skill、cron、team 或 worktree 工具。`MemoryStore.write()` 虽存在（`context/memory.py:15-17`），但 Agent 无法通过工具调用它；`/memory` 也只读（`cli.py:209-212`）。

## 4. 核心能力矩阵

状态口径：**已完整实现**表示在当前项目声明的最小范围内端到端可用；**部分实现**表示真实接入但缺少关键闭环；**只有设计没有接入**表示有类型/代码骨架或配置但真实入口不可用；**未实现**表示当前运行时无对应实现。

| 能力 | 状态 | 源码/测试证据 | 审计判断 |
|---|---|---|---|
| 多轮 tool call loop | 已完整实现 | `runtime/loop.py:75-243`; `tests/test_loop.py:18-53`; `tests/test_loop_integration.py` | 支持单响应多个 tool call、工具失败回传与继续循环，Anthropic block 往返正确。 |
| Anthropic provider | 已完整实现 | `llm/anthropic_client.py:34-166`; `tests/test_anthropic_client.py` | 同步 Messages API、工具 schema 和 block 解析已接入 CLI；需安装 optional dependency 和凭据。未做真实 API 冒烟。 |
| OpenAI provider | 只有设计没有接入 | `llm/openai_client.py:1-8`; `cli.py:40-53` | `complete()` 固定抛错，CLI provider 分支也不接受 `openai`。README 的 `OPENAI_API_KEY` 不能代表支持。 |
| ContextManager/system prompt | 已完整实现 | `context/manager.py:22-97`; `context/prompt.py:4-24` | memory/repo map/task/notification 每次请求动态组装。实现简单但闭环存在。 |
| 上下文压缩 | 部分实现 | `context/compaction.py:94-306`; `tests/test_compaction.py`; `tests/test_compaction_real.py` | 有 Budget -> Snip -> Micro -> LLM summary 与 reactive 路径；预算是字符/JSON 大小而非 tokenizer，tool budget 只看最后一条 tool 消息，摘要失败的主动压缩无降级保护。 |
| repo map | 部分实现 | `context/repo_map.py:7-40`; `tests/test_repo_map.py` | 每轮 AST 扫描 Python，提取类/函数并按字符截断；无非 Python、引用图、相关性排序、缓存和 gitignore 语义。 |
| memory | 部分实现 | `context/memory.py:6-17`; `context/manager.py:45,64`; `tests/test_memory_system.py:195-288` | 文件可跨 session 保留并注入 prompt，但依赖外部预写；无 Agent 工具、自动提取、选择、冲突处理或 consolidation。 |
| allow/deny | 部分实现 | `permissions/policy.py:10-33`; `path_policy.py:8-20`; `shell_policy.py:6-32` | 文件工具有边界和 `.git/.env` 规则，shell 有字符串黑名单；配置项未接入，shell 可用等价写法绕过，local shell 可访问工作区外。 |
| ask/批准 | 只有设计没有接入 | `tools/dispatcher.py:13,30-37,65-74`; `cli.py:118` | dispatcher 支持注入 approval callback，但 `build_loop()` 没传；真实 CLI 无询问 UI，因此 ASK 总是返回未批准。 |
| 后台任务 | 部分实现 | `background/manager.py:13-47`; `tools/builtin/background.py`; `tests/test_background.py` | 可异步执行、写 artifact、注入完成通知；无持久 job、取消、流式日志，daemon thread 随进程退出。 |
| transcript | 部分实现 | `persistence/transcript.py:18-43`; `runtime/loop.py:86,116-117,159-165,223-225` | JSONL 审计链已接入；无脱敏、轮转、并发锁、resume/fork/replay，压缩备份另写不同格式 transcript。 |
| patch rollback | 未实现 | `tools/builtin/edit.py:21-29`; `filesystem.py:33-37` | 写入直接落盘，无 diff、快照、事务或 undo。搜索全仓库也未找到 rollback 实现。 |
| test execution | 部分实现 | `tools/builtin/shell.py:17-25`; `tests/test_integration_scenarios.py:85-103` | 可让模型通过通用 `run_shell` 执行 pytest/ruff 等并读取输出，但无专用测试发现、变更后自动运行、失败归因或 rollback。 |
| 错误恢复 | 部分实现 | `runtime/errors.py:96-172`; `runtime/loop.py:112-199`; `tests/test_error_recovery.py` | 429/529 重试、token escalation、continuation、reactive compact 生效；声明的 fallback model 没有改变真实 request。 |
| hooks | 部分实现 | `hooks/manager.py:19-47`; `hooks/payloads.py:8-21`; `cli.py:56-89` | UserPrompt/PreTool/PostTool/Stop 有调用；SessionStart/End 仅枚举未触发，PostTool 的 deny 结果被忽略，无配置加载。 |
| Local/Docker environment | 部分实现 | `environment/local.py:28-83`; `environment/docker.py:18-189`; `docker_client.py:52-98` | 文件 API 有工作区边界；Docker 命令含网络、内存、CPU、PID、cap 限制，但依赖可用 daemon。本机真实 Docker 测试因 socket 权限失败。 |
| 持久 Task graph | 部分实现 | `tasks/store.py:11-41`; `tasks/graph.py:6-19`; `tests/test_integration_scenarios.py:263-293` | 单 Agent 的文件任务/依赖可用；不是调度器或多 Agent 任务板。 |
| MCP | 只有设计没有接入 | `mcp/client.py:6-9`; `mcp/adapter.py:10-42`; `tools/builtin/mcp.py` | 仅内存 mock client，无 stdio/SSE/HTTP transport、配置、OAuth、资源/提示；LLM 自行调用 `mcp_connect` 后不能使用新工具。 |

## 5. 与上级 README“完整 20 课 Harness”对照

对照基线来自上级 `README.md:211-253,306-329`。这里比较的是当前 `Code-Agent-Harness`，不能把教程其他目录的示例代码算作本项目能力。

| README 能力 | 当前状态 | 说明 |
|---|---|---|
| s01 Agent Loop | 已完整实现 | 单 Agent 循环、stop 和轮次上限已接入。 |
| s02 Tool Use | 已完整实现 | 14 个内置工具统一注册和 dispatch；参数仅依赖工具自身读取，没有通用 JSON Schema 校验。 |
| s03 Permission | 部分实现 | ALLOW/DENY 生效，ASK 无交互闭环，策略可绕过且配置未接入。 |
| s04 Hooks | 部分实现 | 四类事件有调用，SessionStart/End 和完整事件总线缺失。 |
| s05 TodoWrite | 部分实现 | 内存 todo 工具存在，但不持久化、不进入 prompt、无 `/todos`。 |
| s06 Subagent | 未实现 | 无子 Agent 创建、隔离上下文或结果回收。 |
| s07 Skill Loading | 未实现 | 无 skill manifest、发现或按需加载。 |
| s08 Context Compact | 部分实现 | 四层主动压缩与 reactive compact 已接入，但预算和容错不够生产化。 |
| s09 Memory | 部分实现 | 静态文件注入，不是 selection/extraction/consolidation 系统。 |
| s10 System Prompt | 已完整实现 | 当前最小范围的运行时 section 拼装已闭环。 |
| s11 Error Recovery | 部分实现 | 重试/压缩/续写可用，fallback model 只更新状态未作用于请求。 |
| s12 Task System | 部分实现 | JSON 持久任务和直接依赖校验可用，缺少完整图校验和调度。 |
| s13 Background Tasks | 部分实现 | 线程、状态、artifact、通知可用，缺少持久化/取消/日志流。 |
| s14 Cron Scheduler | 未实现 | 无调度器或定时工具。 |
| s15 Agent Teams | 未实现 | 无 teammate 或 mailbox。 |
| s16 Team Protocols | 未实现 | 无请求-响应协议或生命周期握手。 |
| s17 Autonomous Agents | 未实现 | 无 idle loop、自主 claim 或 heartbeat。 |
| s18 Worktree Isolation | 未实现 | 无 git worktree 生命周期或任务目录绑定。 |
| s19 MCP Plugin | 只有设计没有接入 | 仅 mock 演示，且动态注册只在 CLI 特例闭环。 |
| s20 Comprehensive Agent | 部分实现 | 组装了单 Agent 核心子集，不包含 README 所列全部机制。 |

## 6. 适合当前代码的 5 个真实应用场景

以下场景只依赖已接入能力。默认应在**可信代码库**使用；涉及命令执行时，优先启用可用的 Docker sandbox，或人工审查命令。

### 场景 1：中小型 Python 仓库的只读代码问答

Agent 可利用 Python repo map 定位符号，再用 `list_files`、`search_text`、`read_file` 回答“调用链在哪里”“某配置如何生效”“测试覆盖了什么”。这是当前最稳妥的场景，不依赖写入、rollback、OpenAI 或多 Agent。

### 场景 2：边界明确的单点 bug 修复

适合已知文件和已知错误片段的修复：读取证据 -> `edit_file` 首次精确替换 -> `run_shell` 执行指定 pytest。应由现有 Git 工作树承担人工回滚；不适合跨文件重构、自动 patch 冲突解决或要求失败自动复原的任务。

### 场景 3：生成或更新小型文本制品

用 `write_file` 创建配置样例、脚本、测试 fixture 或 Markdown 文档，用 `read_file` 校验结果。适合输出路径和内容要求明确的任务；不适合编辑密钥文件、二进制文件或必须原子地更新多个文件的任务。

### 场景 4：测试、lint 和构建失败诊断

用 `run_shell` 执行用户指定的 `pytest`、`ruff`、`mypy` 或构建命令，结合搜索/读取定位错误并给出结论。Harness 能执行测试但没有专用 test orchestration，所以命令、依赖和安全边界应由用户或可信仓库预先确定。

### 场景 5：单会话中的长命令与任务清单跟踪

把较慢的测试/构建交给 `background_run`，用 `background_check` 或 `/jobs` 查看状态；用 `task_create/list/update` 保留跨 CLI session 的任务清单。适合“命令在后台跑，前台继续分析”的单机流程；CLI 退出后后台线程不保证继续，job 状态也不能恢复。

## 7. 当前缺口与风险优先级

### P0：影响安全或基本承诺

1. **Local shell 不是 bounded workspace。** `cwd=workspace` 不限制绝对路径、`..`、网络或宿主机权限；黑名单只能拦截少量字面命令。不能把 local 模式描述为沙箱。
2. **ASK 无法批准。** 所有安装和识别到的网络命令在 CLI 中只能失败；需要交互 approval handler 才能形成 allow/deny/ask 闭环。
3. **无 rollback。** 写文件、编辑文件与测试不构成事务，失败后不会恢复。
4. **跨平台路径测试失败。** POSIX 上 `Path` 不把反斜杠视为分隔符，`..\\...` 被 policy 判为 ALLOW；测试在 `tests/test_permissions_extended.py:95-106` 已捕获。

### P1：影响真实可用范围

1. 实现并接入 OpenAI provider，或从 README/配置中删除误导性声明。
2. 修复 fallback model：529 后必须重建 request 或将模型作为可变调用参数。
3. 为 memory 增加受控读写/更新工具及提取、冲突和 consolidation 策略。
4. transcript 增加脱敏、session state checkpoint 与 resume；当前 tool input/result 可能持久化敏感数据。
5. background job 增加持久状态、取消、输出读取/跟随和退出处理。
6. MCP 增加真实 transport/config，并让任意连接路径原子地更新主工具注册表。

### P2：工程完整性

1. 加入通用 tool input schema 校验、输出分页/上限和 structured error。
2. repo map 增加缓存、gitignore、非 Python 索引和相关性选择，避免每轮全仓扫描。
3. compaction 改为 provider tokenizer/明确 token 估计，修复多 tool-result 聚合预算并统一 transcript 格式。
4. edit/write 增加 diff preview、快照和 rollback；测试命令可选地与变更事务绑定。
5. 若产品目标确实需要完整 20 课能力，再实现 subagent、skill、cron、team、autonomy 与 worktree；当前不应在应用场景中依赖它们。

## 8. 测试核验结果

### 本次实际执行

- `pytest -q`：**278 passed, 17 failed**，共 295 项。
- 其中 5 项 Docker integration 因当前环境无 `/var/run/docker.sock` 权限失败，不能据此判断 Docker 实现逻辑错误，也不能宣称真实 Docker 隔离已在本机验证。
- 10 项 `tests/test_integration_scenarios.py` 因测试进程中 provider 环境被先前 Anthropic 测试污染，`build_loop()` 得到 `AnthropicClient` 而测试假定 `FakeLLMClient.responses`，属于测试隔离/配置问题。
- 2 项是真实权限缺口：POSIX 环境下 Windows 反斜杠 traversal 字符串未被拒绝。
- 固定 `HARNESS_PROVIDER=fake` 并排除 Docker 后：**288 passed, 2 failed, 5 deselected**；剩余仍是上述路径策略失败。

### 证据强度限制

- Anthropic 测试主要 mock SDK，证明格式转换与接线，不证明当前凭据/网络/模型端点可用。
- integration scenarios 使用脚本化 `FakeLLMClient`，证明 harness 编排路径，不证明真实模型必然选择正确工具。
- Docker 有 command-builder 和 fake-client 单测，但本次没有成功执行真实容器测试。
- `tests/test_compaction_real.py` 的“real”是现实形状的合成消息与 fake summarizer，不是线上长会话 API 测试。

## 9. 面试时能说和不能说

### 能说

- “我实现了一个 Python 单 Agent runtime：统一 LLM request、tool registry/dispatcher、policy、hooks、context 和 JSONL transcript，并让 Anthropic tool-use block 在多轮调用中正确 round-trip。”
- “内置 14 个工具，覆盖工作区读写搜索、shell、后台命令、todo、持久任务和 mock MCP；工具都通过同一个 dispatcher 执行权限、hook 和审计。”
- “实现了多层上下文治理：大 tool result artifact 化、snip、micro compact、LLM summary 和 prompt-too-long reactive compact。”
- “实现了文件型 memory 注入、Python AST repo map、持久 task dependency、daemon 线程后台任务和完成通知。”
- “实现并测试了 429/529 退避、max-token escalation 和 continuation；审计发现 fallback model 尚未真正作用于 request。”
- “测试套件有 295 项；本次受限环境下，排除 Docker 且固定 fake provider 后 288 通过、2 个跨平台路径用例失败。”

### 不能说

- 不能说“支持 Anthropic 和 OpenAI 双 provider”；OpenAI 是抛错占位，CLI 不接收它。
- 不能说“实现了完整 Claude Code”或“完整 20 课能力”；subagent、skills、cron、teams、autonomy、worktree 都不存在。
- 不能说“三级权限 allow/deny/ask 已完整闭环”；ASK 没有真实批准入口，配置也未接入。
- 不能说“shell 在工作区沙箱中安全执行”；默认 local 模式是宿主机 shell，Docker 才有隔离意图且本次真实测试未跑通。
- 不能说“memory 会自动提取并长期学习”；当前只是 `.harness/memory.md` 的读取、写入类和 prompt 注入，Agent 本身不能更新。
- 不能说“支持 patch rollback/自动回滚”；当前写入立即落盘。
- 不能说“支持 session resume”；transcript 是审计日志，不是 session checkpoint。
- 不能说“完整支持 MCP”；当前只有 mock client，且只有 `/mcp connect mock` 特例会动态注册工具。
- 不能把 fake LLM 场景测试说成真实模型端到端测试，也不能把未成功执行的 Docker 测试说成已验证的容器隔离。

## 10. 最终适用边界

当前版本可以作为：

- 展示 Agent Runtime 分层设计和核心 tool loop 的工程作品；
- 在可信本地仓库上运行的受控 coding assistant 原型；
- 上下文压缩、权限路由、任务持久化、后台通知和 transcript 的教学/实验平台。

当前版本不应作为：

- 面向不可信代码或命令的安全执行平台；
- 无人值守、可自动安装/联网的生产 coding agent；
- 需要跨进程恢复、自动回滚、多 Agent 并行或真实 MCP 生态的完整 Claude Code 替代品。
