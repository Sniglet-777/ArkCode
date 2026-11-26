# 测试与验证

在仓库根目录运行下面的命令。

## 本地检查

```bash
python -m pip install -e '.[dev]'
HARNESS_PROVIDER=fake python -m pytest -q -m 'not docker' -s
python -m mypy code_agent_harness tests
python -m ruff check .
```

可运行 [基础演示](../scripts/demo.py) 和 [多文件修复案例](../scripts/demo_multifile.py) 检查安装后的工具调用和权限记录。历史验收结果见 [Full20 验证报告](full20-verification-report.md)。

## Docker 集成测试

测试脚本会检查本地测试镜像，缺少镜像时使用仓库中的 Dockerfile 构建，然后运行 Docker 集成测试。以下命令适用于可以直接运行 Docker 的环境。

```bash
HARNESS_DOCKER_COMMAND=docker bash scripts/test-docker-integration.sh
```

在需要通过 `sudo` 调用 Docker 的 WSL 环境中，使用 `HARNESS_DOCKER_COMMAND='sudo docker' bash scripts/test-docker-integration.sh`。若已经准备好测试镜像，也可直接运行对应测试文件。

```bash
export HARNESS_DOCKER_COMMAND='sudo docker'
export HARNESS_SANDBOX_IMAGE='code-agent-harness-test:local'
python -m pytest tests/test_docker_integration.py -q -s
```

## 真实模型验收

下面的可选检查使用配置中的 Anthropic 兼容网关。在临时工作区验证文件读取、工具参数和同一会话中的追问。

```bash
python -m pip install -e '.[anthropic]'
python scripts/real_model_e2e.py --provider anthropic --model claude-opus-5 \
  --config-file .env --output runs/claude-opus-5-e2e.json
```

[脚本](../scripts/real_model_e2e.py) 从环境变量或指定配置文件读取 `ANTHROPIC_AUTH_TOKEN` 和 `ANTHROPIC_BASE_URL`。以前的运行结果见 [Claude 工具调用验收记录](real-model-verification.md)。
