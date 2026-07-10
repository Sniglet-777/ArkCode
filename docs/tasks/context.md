# context

## 目标

实现模型输入构建系统，负责 system prompt、历史压缩、repo map、memory、task state、background notification 的组合。

## 最小可交付

- `code_agent_harness/context/manager.py`
- `code_agent_harness/context/history.py`
- `code_agent_harness/context/compaction.py`
- `code_agent_harness/context/memory.py`
- `code_agent_harness/context/repo_map.py`
- `code_agent_harness/context/prompt.py`

## Checklist

- [ ] 创建 `context/__init__.py`
- [ ] 定义 `ContextManager`
- [ ] 定义 `ContextBundle`
- [ ] 实现 `PromptBuilder`
- [ ] 实现基础 system prompt
- [ ] system prompt 不包含教学口吻
- [ ] 实现 `HistoryProcessor`
- [ ] 实现最近消息保留策略
- [ ] 实现旧 tool result 截断策略
- [ ] 实现超长输出 artifact 引用策略
- [ ] 实现 `CompactionPipeline`
- [ ] 实现 `MemoryStore`
- [ ] 默认读取 `.harness/memory.md`
- [ ] 实现 `RepoMapBuilder`
- [ ] Repo map 初期支持 Python AST 类/函数/方法签名
- [ ] Repo map 支持 token/字符预算裁剪
- [ ] 注入 task state 摘要
- [ ] 注入 background job notification
- [ ] 编写 history compaction 测试
- [ ] 编写 repo map 测试

## 验收

- [ ] 给定 transcript、memory、tasks、jobs 后，`ContextManager` 能输出稳定 `LLMRequest`
- [ ] 超长 tool result 不会直接塞满上下文
- [ ] repo map 能从 Python 文件中提取符号信息

