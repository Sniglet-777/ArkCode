# Sandbox Environment 正式需求与设计文档

> 日期：2026-06-30  
> 范围：为 Code-Agent-Harness 增加一个可实际运行的 Docker Sandbox 后端，并保留 gVisor 作为可选增强 runtime。  
> 参考：OpenAI Codex 的 sandbox/approval 分层设计、Claude Code 的 permissions + sandbox environments 设计、Docker 官方安全建议、gVisor runsc 容器沙箱模型。

---

## 1. 背景与问题

Code-Agent-Harness 当前已有 `Environment` Protocol、`LocalEnvironment`、`PathPolicy`、`ShellPolicy` 和 `ToolDispatcher`。这些模块能在工具执行前做策略判断，例如：

- 防止 `../` 路径逃逸 workspace。
- 阻止写入 `.git/` 和读取完整 `.env`。
- 对 `rm -rf /`、`shutdown` 等危险命令 DENY。
- 对 `pip install`、`npm install`、`curl`、`wget` 等命令 ASK。

但当前实现本质是**策略层沙箱**，不是 OS/容器级隔离：

- `ProcessRunner` 直接在宿主机上 `subprocess.run(..., shell=True)`。
- Shell 子进程如果绕过字符串策略，仍可访问宿主机能力。
- 后台任务也会在宿主机执行。
- 不能限制网络、CPU、内存、进程数。

因此，本次改进目标是把项目从“策略拦截”升级到“真实隔离可演示”，同时保持项目教学/面试导向、低复杂度、易测试的特点。

---

## 2. 设计目标

### 2.1 必须实现

1. 新增 `DockerEnvironment`，实现现有 `Environment` Protocol。
2. `run_shell` 和 `background_run` 在 Docker sandbox 内执行，而不是宿主机直接执行。
3. 文件读写仍通过 `Environment` 接口，不能让工具绕过环境层。
4. workspace 以受控方式挂载进容器。
5. 默认容器内非 root 用户执行命令。
6. 默认禁用网络，网络访问必须显式开启或通过 ASK 审批。
7. 支持资源限制：内存、CPU、进程数、超时、输出截断。
8. Docker 不可用时给出明确错误，不静默回退到宿主机执行。
9. 保留现有 `PolicyEngine`，让 Docker 负责隔离，Policy 负责语义审批。
10. 增加配置、文档和测试，保持默认 `local` 模式不破坏现有使用。

### 2.2 应该实现

1. 支持长期容器会话，避免每条命令都重新创建镜像环境。
2. 支持 `HARNESS_SANDBOX_RUNTIME=runsc`，在已安装 gVisor 时使用更强 runtime。
3. 支持环境健康检查：Docker CLI 是否存在、daemon 是否可用、镜像是否存在、workspace 是否能挂载。
4. 支持 transcript 记录 sandbox 元数据：backend、image、network、runtime、resource limits。
5. 支持 integration tests 标记，避免普通 CI 必须安装 Docker。

### 2.3 暂不实现

1. 不实现 Firecracker/微虚拟机。
2. 不实现远程 sandbox 服务。
3. 不实现多租户安全模型。
4. 不实现完整 shell AST 解析器。
5. 不默认要求 gVisor。
6. 不让 Docker 模式成为默认模式，避免破坏项目“零运行时依赖”的基本体验。

---

## 3. Docker vs gVisor 取舍

### 3.1 结论

第一阶段选择 **Docker**，第二阶段支持 **Docker + gVisor runsc** 作为可选 runtime。

### 3.2 为什么首选 Docker

| 维度 | Docker | gVisor |
| --- | --- | --- |
| 可用性 | Windows/macOS/Linux 都常见 | 主要面向 Linux，Windows 本机体验弱 |
| 安装门槛 | 较低，开发者熟悉 | 需要安装 `runsc` 并配置 Docker runtime |
| 面试解释成本 | 低，容易演示 | 较高，需要解释用户态内核/系统调用拦截 |
| 与当前项目匹配度 | 高，可以直接实现 `DockerEnvironment` | 更适合作为 Docker runtime 插件 |
| 安全边界 | 容器隔离，需配合非 root、cap drop、资源限制 | 比普通容器更强的内核攻击面隔离 |
| MVP 风险 | 低 | 中高 |

### 3.3 设计定位

Docker 是首发 sandbox backend，用来实现“真实隔离可运行”。

gVisor 不作为单独 Environment，而作为 Docker 的 runtime 选项：

```text
HARNESS_SANDBOX=docker
HARNESS_SANDBOX_RUNTIME=runc   # 默认
HARNESS_SANDBOX_RUNTIME=runsc  # 可选，需要机器已安装 gVisor
```

这样可以保持接口稳定：

```text
Tool -> Environment Protocol -> DockerEnvironment -> docker run/exec
```

当 runtime 从 `runc` 切换到 `runsc` 时，工具层、权限层、Agent Loop 都不需要变化。

---

## 4. 参考设计原则

### 4.1 借鉴 Codex：sandbox 与 approval 分层

Codex 的核心启发不是“固定使用某一种沙箱技术”，而是把安全拆成两层：

1. **Sandbox mode**：定义技术边界，比如只读、workspace-write、full-access。
2. **Approval policy**：定义什么时候需要用户批准，比如联网、越界写入、危险命令。

本项目对应设计：

| Codex 思路 | 本项目落地 |
| --- | --- |
| `sandbox_mode` | `HARNESS_SANDBOX=local|docker` + Docker 网络/挂载/资源限制 |
| `approval_policy` | 现有 `Decision.ALLOW/DENY/ASK` |
| sandbox 内自动执行 | Docker 模式下允许安全命令直接执行 |
| 越界请求批准 | 网络、安装、敏感路径仍走 ASK/DENY |

### 4.2 借鉴 Claude Code：权限规则与隔离环境互补

Claude Code 的核心启发是：权限规则不是 sandbox 的替代品，sandbox 也不是权限系统的替代品。

本项目对应设计：

- `PolicyEngine` 继续负责语义判断：命令类型、路径风险、MCP 工具风险。
- Docker 负责真实隔离：文件系统、进程、网络、资源。
- hooks 继续作为扩展点：可做审计、额外阻断、企业策略。

---

## 5. 总体架构

```text
User / LLM
   |
   v
AgentLoop
   |
   v
ToolDispatcher
   |
   +--> PreToolUse Hooks
   +--> PolicyEngine
   +--> ApprovalHandler
   |
   v
Tool.run(...)
   |
   v
Environment Protocol
   |
   +--> LocalEnvironment      # 现有默认模式
   |
   +--> DockerEnvironment     # 新增真实 sandbox 模式
           |
           +--> DockerClient / DockerCommandRunner
           +--> DockerProcessRunner
           +--> SandboxHealthCheck
```

关键原则：

1. 工具层只依赖 `Environment` Protocol。
2. 权限层不关心底层是 local 还是 docker。
3. Docker 相关实现集中在 `environment/docker.py` 等文件。
4. 默认模式保持 `LocalEnvironment`，显式配置才启用 Docker。

---

## 6. 配置设计

### 6.1 新增配置项

| 环境变量 | 默认值 | 含义 |
| --- | --- | --- |
| `HARNESS_SANDBOX` | `local` | `local` 或 `docker` |
| `HARNESS_SANDBOX_IMAGE` | `python:3.11-slim` | Docker sandbox 镜像 |
| `HARNESS_SANDBOX_NETWORK` | `none` | `none` 或 `bridge` |
| `HARNESS_SANDBOX_RUNTIME` | `runc` | Docker runtime，可设为 `runsc` |
| `HARNESS_SANDBOX_MEMORY` | `512m` | 容器内存限制 |
| `HARNESS_SANDBOX_CPUS` | `1.0` | CPU 限制 |
| `HARNESS_SANDBOX_PIDS` | `128` | 最大进程数 |
| `HARNESS_SANDBOX_USER` | `1000:1000` | 容器内执行用户 |
| `HARNESS_SANDBOX_KEEP_ALIVE` | `true` | 是否复用长期容器 |
| `HARNESS_SANDBOX_WORKDIR` | `/workspace` | 容器内 workspace 路径 |

### 6.2 配置对象

```python
@dataclass(frozen=True)
class SandboxConfig:
    mode: Literal["local", "docker"] = "local"
    image: str = "python:3.11-slim"
    network: Literal["none", "bridge"] = "none"
    runtime: str = "runc"
    memory: str = "512m"
    cpus: str = "1.0"
    pids_limit: int = 128
    user: str = "1000:1000"
    keep_alive: bool = True
    workdir: str = "/workspace"
```

---

## 7. DockerEnvironment 设计

### 7.1 文件操作

MVP 推荐沿用宿主机文件 I/O：

- `read_text` / `write_text` / `list_files` / `search_text` 仍在宿主机上通过 workspace 路径解析执行。
- `run_process` 在容器内执行。
- workspace 挂载到容器 `/workspace`。

原因：

- 现有文件工具和测试改动最小。
- 文件访问仍受 `PathPolicy` 和 `WorkspacePathResolver` 约束。
- Shell 命令无法访问 workspace 之外的宿主机路径。

注意：这意味着文件工具不是“容器内文件工具”，但它们仍通过 harness 策略层控制。真正需要容器约束的是 shell/background 子进程。

### 7.2 进程执行

`DockerProcessRunner.run(command, timeout)` 负责：

1. 确保 sandbox 容器存在。
2. 在容器内执行命令。
3. 注入工作目录 `/workspace`。
4. 捕获 stdout/stderr/exit code。
5. 支持 timeout。
6. 截断输出。
7. 返回 `ProcessResult`。

命令模型：

```text
docker exec <container> sh -lc <command>
```

对于 Windows 宿主机，仍通过 Docker Desktop/WSL2 运行 Linux 容器。容器内 shell 固定为 `sh -lc`，这样行为更可控。

### 7.3 容器启动参数

长期容器启动建议：

```text
docker run -d
  --name code-agent-harness-<session-id>
  --workdir /workspace
  --mount type=bind,src=<workspace>,dst=/workspace
  --network none
  --memory 512m
  --cpus 1.0
  --pids-limit 128
  --cap-drop ALL
  --security-opt no-new-privileges
  --user 1000:1000
  python:3.11-slim
  sleep infinity
```

如果 `HARNESS_SANDBOX_RUNTIME=runsc`：

```text
docker run --runtime=runsc ...
```

### 7.4 网络策略

默认 `--network none`。

当用户执行网络命令：

1. `ShellPolicy` 返回 ASK。
2. 如果用户拒绝，命令不执行。
3. 如果用户批准，但 sandbox network 是 `none`，仍会失败或提示需要启用网络模式。

可选增强：

- `approval_handler` 在批准网络命令时提示：“当前 Docker sandbox 禁网，是否临时启用 bridge network？”
- MVP 不做动态网络切换，只通过配置控制。

### 7.5 生命周期

| 阶段 | 行为 |
| --- | --- |
| CLI 启动 | 根据 `HARNESS_SANDBOX` 构造 environment |
| 第一次命令 | Docker health check + 启动容器 |
| 后续命令 | 复用容器 |
| 会话结束 | 默认停止并删除容器 |
| 异常退出 | 下次启动可清理同名前缀的旧容器 |

容器清理策略：

- 默认清理：`--rm` 不适合长期容器，所以需要显式 `docker rm -f`。
- 容器名带 session id，避免冲突。
- 如果清理失败，给出 warning，不影响 transcript 保存。

---

## 8. 模块改动清单

### 8.1 新增文件

```text
code_agent_harness/environment/docker.py
code_agent_harness/environment/sandbox_config.py
code_agent_harness/environment/docker_client.py
code_agent_harness/environment/health.py
tests/test_docker_environment.py
tests/test_sandbox_config.py
```

### 8.2 修改文件

```text
code_agent_harness/config.py
code_agent_harness/cli.py
code_agent_harness/environment/__init__.py
code_agent_harness/background/manager.py
README.md
docs/tasks/environment.md
docs/tasks/permissions.md
```

### 8.3 不改或尽量少改

```text
tools/builtin/shell.py
tools/builtin/filesystem.py
tools/builtin/edit.py
tools/dispatcher.py
permissions/policy.py
runtime/loop.py
```

这些模块应继续只依赖抽象接口，避免 Docker 细节扩散。

---

## 9. 权限与沙箱关系

### 9.1 执行顺序

```text
PreToolUse Hook
   -> PolicyEngine
   -> ApprovalHandler if ASK
   -> Tool.run
   -> Environment.run_process
   -> Docker sandbox
   -> PostToolUse Hook
   -> TranscriptStore
```

### 9.2 为什么不能只靠 Docker

Docker 能限制“能访问什么资源”，但不能理解“用户意图是否危险”。例如：

- `pip install some-package` 在容器内相对安全，但可能污染实验环境或消耗网络。
- `curl` 在容器内可控，但仍可能泄露 token。
- `rm -rf /workspace` 不会删宿主机根目录，但会删项目挂载目录。

因此仍需要 `ShellPolicy` 和 `PathPolicy`。

### 9.3 为什么不能只靠 Policy

Policy 基于命令字符串和工具输入，无法可靠覆盖：

- shell alias、变量展开、子 shell、脚本内部行为。
- Python/Node 脚本直接访问文件系统。
- 长时间运行、fork bomb、内存爆炸。
- 未识别的联网工具。

因此需要 Docker 提供真实进程隔离和资源限制。

---

## 10. 测试策略

### 10.1 单元测试

不依赖真实 Docker：

- `SandboxConfig` 环境变量解析。
- `DockerCommandBuilder` 生成正确参数。
- Docker 不存在时 health check 返回明确错误。
- `DockerProcessRunner` 用 fake client 验证 timeout、stdout/stderr、exit code。
- Docker 模式不会绕过 `PolicyEngine`。

### 10.2 集成测试

需要 Docker，使用 marker：

```python
@pytest.mark.integration
@pytest.mark.docker
def test_run_shell_executes_inside_container(): ...
```

验证：

1. `pwd` 输出 `/workspace`。
2. 容器内写文件后宿主 workspace 可见。
3. 默认网络不可用。
4. `rm -rf /tmp/x` 只能影响容器。
5. timeout 能终止命令。
6. 大输出被截断。
7. `runsc` 未安装时给出明确错误。

---

## 11. 验收标准

### 11.1 功能验收

- `HARNESS_SANDBOX=local` 时，现有测试全部通过。
- `HARNESS_SANDBOX=docker` 且 Docker 可用时，`run_shell` 在容器中执行。
- `background_run` 在容器中执行。
- Docker 模式默认禁网。
- Docker 模式默认非 root。
- Docker 模式有 CPU/内存/PID 限制。
- Docker 不可用时错误清晰，不静默回退宿主机。
- transcript 能记录 sandbox backend。

### 11.2 安全验收

- Shell 命令不能访问 workspace 挂载目录之外的宿主机文件。
- `PathPolicy` 仍阻止路径逃逸。
- `.env` 仍不能被完整读取。
- `.git` 内部仍不能写入。
- 网络命令仍 ASK。
- 高危命令仍 DENY。

### 11.3 文档验收

- README 说明 Docker sandbox 启用方式。
- README 说明 Docker 与 gVisor 的区别。
- docs 说明本项目 sandbox 边界：策略层 + 容器层。
- 面试文档能解释为什么选择 Docker 首发、gVisor 作为增强。

---

## 12. 风险与缓解

| 风险 | 影响 | 缓解 |
| --- | --- | --- |
| Docker 未安装 | 用户无法使用 Docker 模式 | 默认 local；启动时 health check 给出安装提示 |
| Windows 路径挂载差异 | bind mount 失败 | 使用 `Path.resolve()`，错误信息打印宿主路径和容器路径 |
| 容器用户权限导致无法写文件 | 命令失败 | 默认可配置 `HARNESS_SANDBOX_USER`；文档说明 Windows/macOS 可用默认值 |
| 默认镜像缺少工具 | `git`、`pytest` 等不可用 | 允许用户配置镜像；后续可提供项目专用 Dockerfile |
| 网络默认禁用影响安装依赖 | 用户体验下降 | 明确 ASK + 配置开启网络 |
| gVisor 不可用 | 高安全模式无法运行 | runsc 仅作为可选 runtime，health check 明确报错 |
| 长期容器残留 | 占用资源 | session id 命名 + 启动清理 + 退出清理 |

---

## 13. 推荐实施顺序

1. 增加 `SandboxConfig` 和配置解析。
2. 增加 Docker health check。
3. 增加 `DockerCommandRunner` / fake client。
4. 实现 `DockerProcessRunner`。
5. 实现 `DockerEnvironment`。
6. 在 `cli.build_loop()` 中按配置选择 environment。
7. 接入 background manager，确保后台任务也走同一个 environment。
8. 增加 transcript sandbox metadata。
9. 补充单元测试。
10. 补充 Docker integration tests。
11. 更新 README 和面试文档。
12. 增加 `runsc` runtime 参数和 health check。

---

## 14. 面试话术

> 之前项目的 sandbox 是策略层：PathPolicy 防路径逃逸，ShellPolicy 拦危险命令，Hook 做执行前阻断。但这不能防脚本内部行为，也不能限制网络、CPU、内存和进程数。
>
> 改进方案参考 Codex 的 sandbox/approval 分层和 Claude Code 的 permissions + sandbox environments 思路：我把安全拆成两层，`PolicyEngine` 负责语义审批，`DockerEnvironment` 负责真实运行隔离。首发选择 Docker，因为它跨平台、易演示、和当前 Environment Protocol 最匹配；gVisor 安全性更强，但部署成本更高，所以作为 Docker runtime 的可选增强，通过 `HARNESS_SANDBOX_RUNTIME=runsc` 接入。
>
> 这样项目仍保持默认零依赖 local 模式，但一旦开启 `HARNESS_SANDBOX=docker`，shell 和后台任务都会进入容器执行，默认禁网、非 root、限制资源，并且原有 ALLOW/DENY/ASK 权限体系继续生效。

---

## 15. 官方参考

- OpenAI Codex Sandbox: <https://developers.openai.com/codex/concepts/sandboxing>
- OpenAI Codex Hooks: <https://developers.openai.com/codex/hooks>
- Claude Code Permissions: <https://code.claude.com/docs/en/permissions>
- Claude Code Sandbox Environments: <https://code.claude.com/docs/en/sandbox-environments>
- Docker Engine Security: <https://docs.docker.com/engine/security/>
- gVisor Documentation: <https://gvisor.dev/docs/>
