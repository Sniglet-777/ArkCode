# prograss

## 目标

跟踪 `Code-Agent-Harness` 从课程仓库重构为面试展示工程的模块完成状态。

## 模块 Checklist

- [x] setup
- [x] runtime
- [x] llm
- [x] context
- [x] tools
- [x] permissions
- [x] hooks
- [x] environment
- [x] background
- [x] tasks
- [x] mcp
- [x] persistence
- [x] config
- [x] cli
- [x] testing

## 阶段 Checklist

- [x] Phase 0：工程骨架可安装
- [x] Phase 1：FakeLLM + AgentLoop + ToolDispatcher 最小闭环
- [x] Phase 2：Environment + Permissions + Hooks 接入
- [x] Phase 3：ContextManager + Compaction + RepoMap 接入
- [x] Phase 4：Tasks + Background Jobs 接入
- [x] Phase 5：Mock MCP + CLI + README + 测试矩阵完成

## 完成口径

- [x] `py -3.11 -m compileall code_agent_harness` 通过
- [x] `py -3.11 -m pytest` 通过，12 passed
- [x] `py -3.11 -m mypy code_agent_harness tests` 通过
- [x] `py -3.11 -m ruff check .` 通过
- [x] `python -m code_agent_harness.cli` 入口可导入并可构建 loop
- [x] `/tools` 能列出 builtin tools
- [x] FakeLLM 集成测试能跑通 tool call loop
- [x] README 不包含课程化表达
- [x] 面试演示路径清晰：启动、读文件、执行安全命令、触发权限、查看 transcript

## 验证记录

- [x] Python 3.11.9 环境完成验证
- [x] pytest：12 passed
- [x] mypy：Success, 75 source files
- [x] ruff：All checks passed
- [x] CLI build check：registry loaded 14 builtin tools
