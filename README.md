# Code Agent Harness

一个轻量级的代码 LLM Agent 运行时，专注于模型**外围的工程层**：上下文组装、工具执行、权限检查、生命周期钩子、后台任务、任务状态管理、会话持久化以及 MCP 外部工具集成。

项目目标是提供一个**紧凑、可面试演示、易于测试和扩展**的 Agent 运行时。不训练模型，不依赖真实 LLM 提供商即可运行——默认使用 `FakeLLMClient` 实现确定性验证。

## 核心架构

```mermaid
flowchart TD
    U[用户输入] --> S[AgentSession]
    S --> C[ContextManager]
    C --> L[LLM Adapter]
    L --> D{是否调用工具}
    D -- 否 --> A[最终答案]
    D -- 是 --> T[ToolDispatcher]
    T --> H[Hooks / Policy / Approval]
    H --> E[Environment / Tool]
    E --> R[Tool Result]
    R --> C
```


| 模块                   | 职责                                                               |
| ---------------------- | ------------------------------------------------------------------ |
| `runtime`              | Agent 会话管理与工具调用主循环                                     |
| `llm`                  | LLM 提供商抽象层 +`FakeLLMClient`（默认）                          |
| `context`              | 有优先级/信任边界的系统提示组装、todo 注入、历史压缩与仓库符号映射 |
| `tools`                | 工具注册表、调度器、14 个内置工具                                  |
| `permissions`          | 路径沙箱策略、Shell 命令安全检查                                   |
| `hooks`                | 生命周期钩子注册与执行（6 种事件类型）                             |
| `environment`          | 本地工作区文件 I/O 与进程执行边界                                  |
| `background`           | 异步 Shell 后台任务管理器与通知                                    |
| `tasks`                | 持久化任务、CAS claim、lease 与 agent-scoped durable todo          |
| `mcp`                  | stdio JSON-RPC transport、原子工具发布/断开与内部工具适配          |
| `memory`               | 可审核的记忆 catalog、选择与跨 session 召回                        |
| `persistence`          | transcript、制品、checkpoint、JSON 原子存储与脱敏                  |
| `agents` / `teams`     | 有界 subagent、worktree 隔离、mailbox 与协议状态机                 |
| `scheduler` / `skills` | durable scheduler、可信 skill catalog 与按需加载                   |
| `cli`                  | 交互式命令行入口                                                   |

## 内置工具（14 个）


| 工具名             | 说明                                                           |
| ------------------ | -------------------------------------------------------------- |
| `read_file`        | 读取工作区文件                                                 |
| `write_file`       | 写入工作区文件                                                 |
| `edit_file`        | 编辑工作区文件                                                 |
| `list_files`       | 列出工作区文件                                                 |
| `search_text`      | 全文搜索                                                       |
| `run_shell`        | 执行 Shell 命令                                                |
| `todo_update`      | 更新持久化、按 session/agent 隔离的待办；下一轮自动注入 Prompt |
| `task_create`      | 创建持久化任务                                                 |
| `task_list`        | 列出持久化任务                                                 |
| `task_update`      | 更新任务状态                                                   |
| `background_run`   | 启动后台 Shell 任务                                            |
| `background_check` | 检查后台任务状态                                               |
| `mcp_connect`      | 连接 MCP 服务器                                                |
| `mcp_status`       | 列出已连接的 MCP 服务器                                        |

## 生命周期钩子

系统支持 6 种生命周期事件，通过 `HookManager` 注册处理函数：


| 钩子事件           | 触发时机                           | 典型用途                               |
| ------------------ | ---------------------------------- | -------------------------------------- |
| `SessionStart`     | 会话初始化时                       | 加载上下文、初始化资源                 |
| `UserPromptSubmit` | 用户输入提交后、进入 LLM 前        | 输入验证、注入额外上下文、可阻断请求   |
| `PreToolUse`       | 工具执行前                         | 权限检查、日志记录、可阻断工具调用     |
| `PostToolUse`      | 工具执行后                         | 副作用处理（如自动 git add）、输出检查 |
| `Stop`             | LLM 返回无工具调用、循环即将退出时 | 收尾清理、可强制续跑                   |
| `SessionEnd`       | 会话结束时                         | 资源清理、数据导出                     |

注册方式：

```python
from code_agent_harness.hooks.payloads import HookType, HookResult

# 注册一个 PreToolUse 钩子，匹配所有工具（matcher="*"）
hooks.register(HookType.PRE_TOOL_USE, "*", lambda payload: HookResult(allow=True))

# 注册一个针对特定工具的钩子
hooks.register(HookType.PRE_TOOL_USE, "run_shell", my_shell_hook)
```

## 环境要求

- Python 3.11+
- Windows 用户建议使用 `py -3.11`（如果 `python` 指向旧版本）

## 安装

```bash
cd Code-Agent-Harness

# 基础安装（零运行时依赖）
pip install -e .

# 安装开发依赖（测试、类型检查、代码风格）
pip install -e ".[dev]"
```

无需 API Key 即可运行默认的 `FakeLLMClient` 运行时。

## 启动 CLI

```bash
python -m code_agent_harness.cli
```

启动后进入交互式 REPL，支持以下斜杠命令：


| 命令                | 说明                                                        |
| ------------------- | ----------------------------------------------------------- |
| `/help`             | 显示可用命令                                                |
| `/status`           | 显示会话 ID 和日志路径                                      |
| `/tools`            | 列出已注册的内置工具                                        |
| `/hooks`            | 列出已注册的生命周期钩子                                    |
| `/jobs`             | 列出后台任务                                                |
| `/tasks`            | 列出持久化任务                                              |
| `/mcp`              | 查看 MCP 服务器状态                                         |
| `/mcp connect mock` | 本地 mock 演示；正式 stdio JSON-RPC 连接由`MCPManager` 配置 |
| `/memory`           | 显示记忆文件路径和内容                                      |
| `/compact`          | 显示上下文压缩状态                                          |
| `/exit`             | 退出 CLI                                                    |

非斜杠命令输入会通过 Agent 循环发送给 LLM 处理。

## Session、Context 与 Memory

- **Session**：每个 `AgentSession` 保存独立消息历史、执行 scope 和 transcript；checkpoint
  使用 provider-neutral message schema，进程重启后可恢复，窗口之间不会互相污染。
- **Context 压缩**：每轮按 token/字符预算处理历史；大工具结果先制品化/截断，再做 micro、
  snip 或 summary 压缩，同时保持 tool-use/tool-result 成对、不丢失近期目标和失败信息。
- **Memory 召回**：长期记忆以带来源、scope、置信度、状态和版本的记录管理。候选默认
  `pending`，经批准后才跨 session 按相关性选择并以受信任边界注入 Prompt；秘密和注入式
  内容会被拒绝或脱敏，记录可拒绝、删除和回滚。

## Docker Sandbox

默认运行模式是 `local`，保持零 Docker 依赖。需要真实容器隔离时显式开启：

```bash
HARNESS_SANDBOX=docker python -m code_agent_harness.cli
```

Docker 模式下，`run_shell` 和 `background_run` 会通过长期 Docker 容器执行；文件读写仍通过 `Environment` 接口在宿主 workspace 内完成，并继续受 `PathPolicy` 约束。容器默认使用非 root 用户、禁用网络、drop capabilities、启用 `no-new-privileges`，并设置内存、CPU、PID 和超时/输出截断限制。Docker 不可用时会返回明确错误，不会静默退回宿主机执行。


| 变量                      | 默认值             | 说明                                      |
| ------------------------- | ------------------ | ----------------------------------------- |
| `HARNESS_SANDBOX`         | `local`            | `local` 或 `docker`                       |
| `HARNESS_SANDBOX_IMAGE`   | `python:3.11-slim` | Docker sandbox 镜像                       |
| `HARNESS_SANDBOX_NETWORK` | `none`             | `none` 或 `bridge`                        |
| `HARNESS_SANDBOX_RUNTIME` | `runc`             | Docker runtime；可设为`runsc` 使用 gVisor |
| `HARNESS_SANDBOX_MEMORY`  | `512m`             | 容器内存限制                              |
| `HARNESS_SANDBOX_CPUS`    | `1.0`              | CPU 限制                                  |
| `HARNESS_SANDBOX_PIDS`    | `128`              | 最大进程数                                |
| `HARNESS_SANDBOX_USER`    | `1000:1000`        | 容器内执行用户                            |
| `HARNESS_SANDBOX_WORKDIR` | `/workspace`       | 容器内 workspace 挂载点                   |

Docker 是首发 sandbox backend，便于跨平台演示和测试。gVisor 不作为单独 backend，而是 Docker runtime 增强：机器已安装并配置 `runsc` 后，设置 `HARNESS_SANDBOX_RUNTIME=runsc` 即可让同一个 `DockerEnvironment` 使用更强的用户态内核隔离。

WSL 中如果当前用户没有加入 `docker` 组，可以用 `sudo docker` 临时运行集成测试。注意：分行写 `HARNESS_DOCKER_COMMAND='sudo docker'` 只会创建 shell 变量，Python 进程读不到；要么写在同一条命令前，要么先 `export`。

```bash
# 推荐：脚本会导出变量、检查/构建本地 busybox 测试镜像，并运行真实 Docker 测试
bash scripts/test-docker-integration.sh

# 等价手工写法
export HARNESS_DOCKER_COMMAND='sudo docker'
export HARNESS_SANDBOX_IMAGE='code-agent-harness-test:local'
python3 -m pytest tests/test_docker_integration.py -q -s
```

## 测试

```bash
# 当前实测：404 passed、5 个 Docker 条件用例 deselected
HARNESS_PROVIDER=fake python3 -m pytest -q -m 'not docker' -s

# 类型检查（mypy strict 模式）
mypy code_agent_harness tests

# 代码风格检查
ruff check .

# 一次性运行所有质量门禁
HARNESS_PROVIDER=fake python3 -m pytest -q -m 'not docker' -s && \
  mypy code_agent_harness && ruff check code_agent_harness scripts/real_model_e2e.py
```

### 真实模型验收（按需运行）

默认测试只使用 `FakeLLMClient`，以保证可重复性。需要验证真实模型的 Function Calling
闭环时，可使用：

```bash
pip install -e '.[anthropic]'
python scripts/real_model_e2e.py --provider anthropic --model claude-opus-5 \
  --config-file .env --output runs/claude-opus-5-e2e.json
```

脚本在临时工作区创建一个只读 fixture，并断言模型：根据 `read_file` 的 JSON Schema
选择工具、生成精确 `path` 参数、接收结果后继续同一 Agent loop、返回答案，并在同一
session 中完成无需工具的追问。输出的 trace 不包含 API key。

已通过的 Claude 真实模型运行记录见
[docs/real-model-verification.md](docs/real-model-verification.md)。

## 配置

通过环境变量或 `.env` 文件配置：


| 变量                                      | 说明                                | 默认值       |
| ----------------------------------------- | ----------------------------------- | ------------ |
| `HARNESS_PROVIDER`                        | LLM 提供商                          | `fake`       |
| `HARNESS_MODEL`                           | 模型名称                            | `fake-model` |
| `HARNESS_WORKSPACE`                       | 工作区路径                          | 当前目录     |
| `HARNESS_MAX_TURNS`                       | 最大对话轮次                        | `30`         |
| `HARNESS_CONTEXT_LIMIT`                   | 上下文字符限制                      | `120000`     |
| `ANTHROPIC_API_KEY`                       | Anthropic API Key                   | —           |
| `ANTHROPIC_AUTH_TOKEN`                    | Anthropic-compatible 网关认证 token | —           |
| `ANTHROPIC_BASE_URL` / `HARNESS_BASE_URL` | Anthropic-compatible 网关地址       | —           |
| `OPENAI_API_KEY`                          | OpenAI API Key                      | —           |
| `HARNESS_SANDBOX`                         | sandbox backend                     | `local`      |

复制 `.env.example` 为 `.env` 并按需修改。

## 演示路径

适合面试或技术演示的流程：

1. 启动 CLI：`python -m code_agent_harness.cli`
2. `/tools` — 展示运行时工具面
3. `/hooks` — 展示生命周期钩子
4. 通过 `MCPManager` 配置 stdio JSON-RPC server；外部 MCP 工具默认走 `ASK` 审批
5. `/status` — 展示会话追踪和日志位置
6. 输入普通提示 — 体验 `FakeLLMClient` 循环
7. 运行质量门禁 — 展示测试覆盖率和类型安全

## 项目结构

```
Code-Agent-Harness/
├── pyproject.toml              # 项目元数据、依赖、工具配置
├── .env.example                # 环境变量模板
├── README.md                   # 本文件
├── code_agent_harness/         # 主包（16 个能力模块）
│   ├── cli.py                  #   CLI 入口 + build_loop() 工厂
│   ├── config.py               #   配置加载
│   ├── agents/                 #   有界 subagent supervisor
│   ├── background/             #   后台任务管理
│   ├── context/                #   上下文组装
│   ├── environment/            #   工作区抽象
│   ├── hooks/                  #   生命周期钩子
│   ├── llm/                    #   LLM 提供商抽象
│   ├── mcp/                    #   MCP 集成
│   ├── memory/                 #   可审核长期记忆
│   ├── permissions/            #   权限策略引擎
│   ├── persistence/            #   持久化层
│   ├── runtime/                #   Agent 主循环
│   ├── scheduler/              #   durable cron/schedule
│   ├── skills/                 #   trusted skill registry
│   ├── tasks/                  #   任务管理
│   ├── teams/                  #   mailbox 与团队协议
│   └── tools/                  #   工具系统 + 内置工具
├── tests/                      # 44 个 test_*.py 模块；另含 fixtures/conftest
├── docs/                       # 设计、验收和真实模型报告
└── scripts/                    # Docker 与真实模型验收入口
```
