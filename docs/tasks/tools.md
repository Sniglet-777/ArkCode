# tools

## 目标

实现工具定义、注册、路由和结果规范化，让模型可通过统一接口操作代码工作区。

## 最小可交付

- `code_agent_harness/tools/base.py`
- `code_agent_harness/tools/registry.py`
- `code_agent_harness/tools/dispatcher.py`
- `code_agent_harness/tools/builtin/`

## Checklist

- [ ] 创建 `tools/__init__.py`
- [ ] 创建 `tools/builtin/__init__.py`
- [ ] 定义 `Tool` Protocol
- [ ] 定义 `ToolContext`
- [ ] 定义 `ToolResult`
- [ ] 定义 `ToolRegistry`
- [ ] 支持注册单个 tool
- [ ] 支持批量注册 builtin tools
- [ ] 支持通过 name 获取 tool spec
- [ ] 定义 `ToolDispatcher`
- [ ] dispatcher 处理未知工具
- [ ] dispatcher 捕获工具异常并返回失败结果
- [ ] 实现 `read_file`
- [ ] 实现 `write_file`
- [ ] 实现 `edit_file`
- [ ] 实现 `search_text`
- [ ] 实现 `list_files`
- [ ] 实现 `run_shell`
- [ ] 实现 `todo_update`
- [ ] 接入 task tools 占位：`task_create`、`task_list`、`task_update`
- [ ] 接入 background tools 占位：`background_run`、`background_check`
- [ ] 接入 MCP tools 占位：`mcp_connect`、`mcp_status`
- [ ] 规范化空输出
- [ ] 规范化超长输出
- [ ] 编写 dispatcher 单元测试

## 验收

- [ ] `ToolRegistry.list_specs()` 能返回所有 builtin tool specs
- [ ] `ToolDispatcher.dispatch()` 能执行 `read_file`
- [ ] 未知工具返回失败 `ToolResult`，不抛出未处理异常

