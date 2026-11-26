# Code Agent Harness

面向代码仓库多轮任务的本地 Python Agent 运行时，支持受权限策略约束的工具调用和可回溯的会话记录。

[快速开始](#快速开始) · [工程案例](#工程案例) · [文档](#文档)

![从自然语言指令、模型行动计划到工具调用及结果回传，同一组测试由 2 项失败变为 3 项通过](docs/assets/multifile-demo.gif)

## 快速开始

需要 Python 3.11 或更高版本。以下命令适用于 macOS 和 Linux，Windows 用户见 [PowerShell 安装](docs/usage.md#windows-powershell-安装)。

```bash
git clone https://github.com/Sniglet-777/Code-Agent-Harness.git
cd Code-Agent-Harness
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

### 运行演示

```bash
python scripts/demo.py
```

演示在临时工作区修改示例文件，并拦截对受保护文件的写入。成功时会输出 `PASS: calculator.py repaired, .env not created.`。

### 配置模型后使用 CLI

按 [模型配置](docs/usage.md#模型配置) 安装对应 SDK、设置模型名和凭据，再进入目标代码仓库启动。

```bash
code-agent-harness
```

输入 `/help` 查看命令，或输入任务开始交互。

## 核心能力

- **模型与工具**　接入 Anthropic 和 OpenAI 模型，在会话中调用文件、Shell 与 MCP 工具，并将工具结果交回模型。
- **权限与会话记录**　在执行工具前检查路径和命令策略，通过 JSONL 会话记录核对工具调用、策略决策与执行结果。
- **长会话与后台任务**　按预算压缩历史，将工作区记忆和后台任务完成通知带入后续模型请求。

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

- [运行时架构](docs/full20-architecture.md) · [能力矩阵](docs/full20-final-capability-matrix.md)
- [模型与运行配置](docs/usage.md#模型配置) · [Docker 命令隔离](docs/usage.md#docker-命令隔离)
- [测试与验证](docs/testing.md) · [真实模型验收记录](docs/real-model-verification.md)

## 许可与致谢

本项目采用 [MIT 许可](LICENSE)。

感谢 [learn-claude-code](https://github.com/shareAI-lab/learn-claude-code) 提供早期实现参考。
