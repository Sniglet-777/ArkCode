# 测试与验证

在仓库根目录运行下面的命令。

## 本地检查

```bash
python -m pip install -e '.[dev,anthropic]'
HARNESS_PROVIDER=fake python -m pytest -q -m 'not docker' -s
python -m mypy code_agent_harness
python -m ruff check .
```

可运行 [基础演示](../scripts/demo.py) 和 [多文件修复案例](../scripts/demo_multifile.py) 检查安装后的工具调用和权限记录。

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
