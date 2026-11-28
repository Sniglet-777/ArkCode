# ArkCode

[![CI](https://github.com/Sniglet-777/ArkCode/actions/workflows/test.yml/badge.svg)](https://github.com/Sniglet-777/ArkCode/actions/workflows/test.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue)
[![mypy strict](https://img.shields.io/badge/mypy-strict-blue)](pyproject.toml)
[![core deps 0](https://img.shields.io/badge/core%20deps-0-brightgreen)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

面向代码仓库多轮任务的轻量级 Python Coding Agent 运行时。核心运行时零外部依赖，内置四层上下文压缩、路径与命令权限门禁、Docker 非 root 隔离沙箱及可回溯的脱敏 JSONL 审计轨迹。

[核心亮点](#核心亮点) · [系统架构](#系统架构) · [快速开始](#快速开始) · [工程案例](#工程案例) · [文档](#文档)

![从自然语言指令、模型行动计划到工具调用及结果回传，同一组测试由 2 项失败变为 3 项通过](docs/assets/multifile-demo.gif)

## 核心亮点

- **零核心依赖与严格工程约束**。核心运行时仅使用 Python 3.11+ 标准库（`dependencies = []`），模型 SDK 可选安装。项目通过 `mypy --strict`、Ruff 和 400+ 项自动化测试。
- **四层上下文压缩与 AST 仓库映射**。`ContextManager` 聚合基于抽象语法树（AST）的仓库符号索引（RepoMap）、工作区记忆与后台任务通知。压缩管线依次执行 Tool Output Budget → Micro Compact → Snip Compact → LLM Summary，并强制校验 `tool_call` 与 `tool_result` 的成对不变量。固定合成长会话样本从 601,240 字节压缩至 81,369 字节（约 601 KB → 81 KB，7.39:1）。
- **纵深安全门禁与 Docker 沙箱**。运行时提供 6 类生命周期 Hooks。工具调用统一经过 Schema 校验与路径或 Shell 策略检查（Allow / Ask / Deny），需要审批时校验一次性凭据。Docker 沙箱以非 root 用户运行，支持断网（`--network none`）、裁剪 Linux capabilities、`no-new-privileges` 和可选的 gVisor（`runsc`）。
- **可回溯审计与持久状态边界**。运行时在写入 JSONL 前递归脱敏。支持与模型提供商无关的 Checkpoint、基于版本与租约的任务队列 CAS（比较并交换）、后台任务状态对账、Git Worktree 隔离及 stdio MCP 工具接入。

## 系统架构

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

模块职责、并发取消语义与持久化边界见 [架构设计](docs/architecture.md) 和 [安全模型](docs/security.md)。

## 快速开始

需要 Python 3.11 或更高版本。以下命令适用于 macOS 和 Linux，Windows 用户见 [PowerShell 安装](docs/usage.md#windows-powershell-安装)。

```bash
git clone https://github.com/Sniglet-777/ArkCode.git
cd ArkCode
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

### 运行离线演示

演示无需 API Key。它会在临时工作区修复 `calculator.py`，并拦截对受保护文件 `.env` 的写入。

```bash
python scripts/demo.py
```

成功时输出 `PASS: calculator.py repaired, .env not created.`。

### 连接模型启动 CLI

按 [模型配置](docs/usage.md#模型配置) 安装所需的可选 SDK（`python -m pip install '.[anthropic]'` 或 `python -m pip install '.[openai]'`）并配置环境变量。进入目标代码仓库后运行以下命令。

```bash
arkcode
```

启用 Docker 命令隔离时，运行以下命令。

```bash
HARNESS_SANDBOX=docker arkcode
```

进入交互后，输入 `/help` 查看内置命令，输入 `/tools` 查看已注册工具，输入 `/status` 查看会话 ID 与轨迹路径。

## 工程案例

### 修复任务超时优先级

示例中，命令行和项目配置指定的超时值都没有生效。修复后按 **命令行参数 → 项目配置 → 内置默认值** 的顺序取值。

| 修改位置 | 修复内容 |
| --- | --- |
| `job_plan.py` | 把命令行指定的超时传给解析函数。 |
| `job_options.py` | 从项目配置读取超时，缺省时使用内置默认值。 |

**验证结果**　同一组 3 项回归测试中，修复前 2 项失败，修复后 3 项通过。测试文件保持原样。

安装后，在仓库根目录运行以下命令。

```bash
python scripts/demo_multifile.py
```

`FakeLLMClient` 提供预设工具调用，由运行时实际修改文件并运行测试。脚本会输出文件差异、测试结果和脱敏执行轨迹。[案例脚本](scripts/demo_multifile.py) · [业务文件与回归测试](examples/multifile-fix)

## 文档

- [架构设计](docs/architecture.md)
- [安全模型](docs/security.md)
- [使用指南](docs/usage.md)
- [测试与验证](docs/testing.md)

## 许可与致谢

本项目采用 [MIT 许可](LICENSE)。

感谢 [learn-claude-code](https://github.com/shareAI-lab/learn-claude-code) 提供早期实现参考。
