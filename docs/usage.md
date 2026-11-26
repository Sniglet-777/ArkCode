# 使用指南

## Windows PowerShell 安装

在仓库根目录用已安装的 Python 3.11 或更高版本创建虚拟环境。以下示例使用 Python 3.11。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
```

激活虚拟环境后，按 [快速开始](../README.md#快速开始) 运行演示，或配置模型后启动 CLI。

## 模型配置

在仓库根目录安装对应的模型 SDK，通过环境变量设置模型提供商、模型名和凭据。

| 提供商 | 安装命令 | `HARNESS_PROVIDER` | 凭据 |
| --- | --- | --- | --- |
| Anthropic | `python -m pip install '.[anthropic]'` | `anthropic` | `ANTHROPIC_API_KEY` 或兼容网关的 `ANTHROPIC_AUTH_TOKEN` |
| OpenAI | `python -m pip install '.[openai]'` | `openai` | `OPENAI_API_KEY` |

将 `HARNESS_MODEL` 设为提供商支持的模型名。在目标代码仓库中运行 `code-agent-harness`。用 `/help` 查看可用命令，用 `/tools` 查看工具，用 `/status` 查看会话 ID 和日志路径。

安装 `.[anthropic]` 后，CLI 也可加载 `.env`。在仓库中运行时，可以复制 [`.env.example`](../.env.example) 为 `.env`，再填写对应变量。环境变量的值优先。

## 运行时配置

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `HARNESS_PROVIDER` | 模型提供商 | `fake` |
| `HARNESS_MODEL` | 模型名 | `fake-model` |
| `HARNESS_WORKSPACE` | 工作区路径 | 当前目录 |
| `HARNESS_MAX_TURNS` | 最大对话轮次 | `30` |
| `HARNESS_CONTEXT_LIMIT` | 上下文字符限制 | `120000` |
| `ANTHROPIC_API_KEY` | Anthropic API 密钥 | — |
| `ANTHROPIC_AUTH_TOKEN` | Anthropic 兼容网关令牌 | — |
| `HARNESS_BASE_URL` | 覆盖模型服务地址 | — |
| `ANTHROPIC_BASE_URL` | Anthropic 兼容地址。未设置 `HARNESS_BASE_URL` 时使用 | — |
| `OPENAI_API_KEY` | OpenAI API 密钥 | — |
| `HARNESS_SANDBOX` | 命令执行环境 | `local` |

默认的 `fake` 提供商对普通输入返回预设响应。仓库的 [演示脚本](../scripts/demo.py) 则用预设工具调用验证运行时。

## Docker 命令隔离

Shell 命令默认在本地工作区执行。设置 `HARNESS_SANDBOX=docker` 可让 `run_shell` 和 `background_run` 在 Docker 中执行。

```bash
HARNESS_SANDBOX=docker code-agent-harness
```

文件工具仍在宿主工作区执行，继续受路径策略约束。Docker 命令环境默认以非 root 用户运行、关闭网络、移除 Linux capabilities 并启用 `no-new-privileges`。命令受资源、超时和输出长度限制。Docker 不可用时，命令返回错误。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `HARNESS_SANDBOX` | `local` | `local` 或 `docker` |
| `HARNESS_SANDBOX_IMAGE` | `python:3.11-slim` | 容器镜像 |
| `HARNESS_SANDBOX_NETWORK` | `none` | `none` 或 `bridge` |
| `HARNESS_SANDBOX_RUNTIME` | `runc` | Docker runtime |
| `HARNESS_SANDBOX_MEMORY` | `512m` | 内存限制 |
| `HARNESS_SANDBOX_CPUS` | `1.0` | CPU 限制 |
| `HARNESS_SANDBOX_PIDS` | `128` | 进程数限制 |
| `HARNESS_SANDBOX_USER` | `1000:1000` | 容器内运行用户 |
| `HARNESS_SANDBOX_WORKDIR` | `/workspace` | 容器内工作区挂载点 |
| `HARNESS_SANDBOX_KEEP_ALIVE` | `true` | 复用工作容器 |
| `HARNESS_DOCKER_COMMAND` | `docker` | Docker 命令 |

已在 Docker 中安装并配置 gVisor 时，可将 `HARNESS_SANDBOX_RUNTIME` 设为 `runsc`。更多细节见 [Docker 环境设计](sandbox-environment-design.md) 和 [Docker 集成测试](testing.md#docker-集成测试)。
