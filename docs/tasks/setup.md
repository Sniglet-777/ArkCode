# setup

## 目标

建立正式 Python 工程骨架，让 `Code-Agent-Harness` 从文档目录变成可安装、可测试、可运行的 package。

## 最小可交付

- `pyproject.toml`
- `.env.example`
- `.gitignore`
- `README.md`
- `code_agent_harness/` package 根目录
- `tests/` 测试根目录

## Checklist

- [ ] 创建 `Code-Agent-Harness/pyproject.toml`
- [ ] 配置项目名 `code-agent-harness`
- [ ] 配置 Python 版本 `>=3.11`
- [ ] 添加最小依赖：`python-dotenv`、`pydantic`、`rich`
- [ ] 添加可选 LLM 依赖：`anthropic`、`openai`
- [ ] 配置 CLI entry point：`code-agent-harness = "code_agent_harness.cli:main"`
- [ ] 创建 `code_agent_harness/__init__.py`
- [ ] 创建 `code_agent_harness/config.py`
- [ ] 创建 `code_agent_harness/logging.py`
- [ ] 创建 `tests/` 目录
- [ ] 创建 `.env.example`
- [ ] 创建 `harness.toml.example`
- [ ] 创建正式工程口径 `README.md`
- [ ] README 中移除课程、章节、s01-s20、教学演进表述
- [ ] 本地执行 `python -m compileall code_agent_harness`
- [ ] 本地执行 `pytest`

## 验收

```powershell
cd E:\Project\learn-claude-code\Code-Agent-Harness
python -m compileall code_agent_harness
pytest
```

