# runtime

## 目标

实现 agent 主循环，串联 context、LLM、tool dispatcher、hooks、transcript，形成最小可运行闭环。

## 最小可交付

- `code_agent_harness/runtime/loop.py`
- `code_agent_harness/runtime/session.py`
- `code_agent_harness/runtime/events.py`
- `code_agent_harness/runtime/models.py`
- `code_agent_harness/runtime/errors.py`

## Checklist

- [ ] 创建 `runtime/__init__.py`
- [ ] 定义 `AgentSession`
- [ ] 定义 `AgentLoop`
- [ ] 定义 `AgentTurnResult`
- [ ] 定义 runtime event 基础模型
- [ ] 定义 runtime 错误类型
- [ ] `AgentLoop` 接收 `LLMClient`
- [ ] `AgentLoop` 接收 `ContextManager`
- [ ] `AgentLoop` 接收 `ToolDispatcher`
- [ ] `AgentLoop` 接收 `HookManager`
- [ ] `AgentLoop` 接收 `TranscriptStore`
- [ ] 实现 `run_turn(user_input: str)`
- [ ] 实现 `continue_until_stop()`
- [ ] 支持 max turns 限制
- [ ] 支持无 tool call 时停止
- [ ] 支持有 tool call 时执行工具并追加 tool result
- [ ] 所有 turn 写入 transcript event
- [ ] 使用 `FakeLLMClient` 写 runtime 最小闭环测试

## 验收

- [ ] Fake LLM 第一次返回 tool call，第二次返回 final text
- [ ] `AgentLoop.run_turn()` 能返回 final answer
- [ ] transcript 中能看到 user input、assistant response、tool call、tool result

