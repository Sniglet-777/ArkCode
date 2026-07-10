# environment

## 目标

封装 workspace、文件访问和进程执行，为未来 Docker/remote backend 预留接口。

## 最小可交付

- `code_agent_harness/environment/base.py`
- `code_agent_harness/environment/local.py`
- `code_agent_harness/environment/workspace.py`
- `code_agent_harness/environment/process.py`
- `code_agent_harness/environment/sandbox_config.py`
- `code_agent_harness/environment/docker_client.py`
- `code_agent_harness/environment/health.py`
- `code_agent_harness/environment/docker.py`

## Sandbox 边界

`LocalEnvironment` 仍是默认模式。设置 `HARNESS_SANDBOX=docker` 后，shell 和后台任务通过 `DockerEnvironment` 进入容器执行；文件工具仍通过 `Environment` 接口和 `WorkspacePathResolver` 访问宿主 workspace，继续受路径策略保护。这样保留教学项目的简单性，同时给进程执行提供真实隔离。

Docker 模式默认 `--network none`、`--user 1000:1000`、`--cap-drop ALL`、`--security-opt no-new-privileges`，并配置内存、CPU、PID 限制。`HARNESS_SANDBOX_RUNTIME=runsc` 会把 gVisor 作为 Docker runtime 使用，不改变工具层接口。

## Checklist

- [ ] 创建 `environment/__init__.py`
- [ ] 定义 `Environment` Protocol
- [ ] 定义 `ProcessResult`
- [ ] 实现 `WorkspacePathResolver`
- [ ] 路径解析使用 workspace root
- [ ] 路径越界返回明确错误
- [ ] 实现 `LocalEnvironment`
- [ ] 实现 `read_text`
- [ ] 实现 `write_text`
- [ ] 实现 `list_files`
- [ ] 实现 `search_text`
- [ ] 实现 `run_process`
- [ ] process 支持 timeout
- [ ] process 捕获 stdout
- [ ] process 捕获 stderr
- [ ] process 捕获 exit code
- [ ] process 输出支持字符限制
- [ ] 支持 `HARNESS_SANDBOX=local|docker`
- [ ] Docker 模式下 shell/background 在容器内执行
- [ ] Docker 不可用时返回明确错误
- [ ] transcript 记录 sandbox metadata
- [ ] tools 只通过 `Environment` 访问文件和 shell
- [ ] 编写路径解析测试
- [ ] 编写 process runner 测试

## 验收

- [ ] `LocalEnvironment.resolve_path("../x")` 不允许逃逸 workspace
- [ ] `run_process` 超时返回可识别失败结果
- [ ] builtin tools 不直接调用 `Path.cwd()` 或裸 `subprocess.run`
- [ ] Docker 模式默认禁网、非 root，并设置资源限制
