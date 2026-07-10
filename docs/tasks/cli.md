# cli

## 目标

实现可面试展示的交互入口，能启动 agent、处理审批、查看状态和退出 session。

## 最小可交付

- `code_agent_harness/cli.py`

## Checklist

- [ ] 实现 `main()`
- [ ] 加载 `HarnessConfig`
- [ ] 初始化 `LocalEnvironment`
- [ ] 初始化 `TranscriptStore`
- [ ] 初始化 `ToolRegistry`
- [ ] 注册 builtin tools
- [ ] 初始化 `PolicyEngine`
- [ ] 初始化 `HookManager`
- [ ] 初始化 `ContextManager`
- [ ] 根据 provider 初始化 LLM client
- [ ] 初始化 `AgentLoop`
- [ ] 实现交互式输入循环
- [ ] 实现 `/help`
- [ ] 实现 `/status`
- [ ] 实现 `/tools`
- [ ] 实现 `/hooks`
- [ ] 实现 `/jobs`
- [ ] 实现 `/tasks`
- [ ] 实现 `/memory`
- [ ] 实现 `/compact`
- [ ] 实现 `/mcp`
- [ ] 实现 `/exit`
- [ ] 实现 permission ask 确认流程
- [ ] session 结束时打印 transcript 路径
- [ ] 编写 CLI smoke test

## 验收

- [ ] `python -m code_agent_harness.cli` 可以启动
- [ ] `/tools` 可以列出 builtin tools
- [ ] policy 返回 ask 时 CLI 能让用户确认或拒绝

