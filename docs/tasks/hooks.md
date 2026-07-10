# hooks

## 目标

实现生命周期 hook 系统，使审计、权限补充、质量门禁可以独立于工具实现。

## 最小可交付

- `code_agent_harness/hooks/manager.py`
- `code_agent_harness/hooks/config.py`
- `code_agent_harness/hooks/executor.py`
- `code_agent_harness/hooks/payloads.py`

## Checklist

- [ ] 创建 `hooks/__init__.py`
- [ ] 定义 hook 类型：`SessionStart`
- [ ] 定义 hook 类型：`UserPromptSubmit`
- [ ] 定义 hook 类型：`PreToolUse`
- [ ] 定义 hook 类型：`PostToolUse`
- [ ] 定义 hook 类型：`Stop`
- [ ] 定义 hook 类型：`SessionEnd`
- [ ] 定义 hook payload 模型
- [ ] 定义 hook result 模型
- [ ] 实现 matcher：精确匹配
- [ ] 实现 matcher：通配符 `*`
- [ ] 实现 `HookManager`
- [ ] 实现同步 hook 执行
- [ ] 支持 hook timeout
- [ ] 支持 hook 返回 `deny`
- [ ] 支持 hook 返回 `additional_context`
- [ ] `AgentLoop` 接入 `UserPromptSubmit`
- [ ] `ToolDispatcher` 接入 `PreToolUse`
- [ ] `ToolDispatcher` 接入 `PostToolUse`
- [ ] `AgentLoop` 接入 `Stop`
- [ ] 编写 hook 阻断测试

## 验收

- [ ] `PreToolUse` hook 可以阻断指定工具
- [ ] `UserPromptSubmit` hook 可以注入额外上下文
- [ ] hook 执行失败不会导致 runtime 崩溃，除非配置为 required

