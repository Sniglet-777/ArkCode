# mcp

## 目标

实现 MCP 工具接入层，将外部工具标准化为内部 Tool，先用 mock server 跑通链路。

## 最小可交付

- `code_agent_harness/mcp/client.py`
- `code_agent_harness/mcp/registry.py`
- `code_agent_harness/mcp/adapter.py`
- `code_agent_harness/mcp/mock_server.py`

## Checklist

- [ ] 创建 `mcp/__init__.py`
- [ ] 定义 `MCPServerConfig`
- [ ] 定义 `MCPToolSpec`
- [ ] 实现 `MCPRegistry`
- [ ] 支持注册 server
- [ ] 支持列出 server status
- [ ] 实现 `MockMCPServer`
- [ ] mock server 支持 `list_tools`
- [ ] mock server 支持 `call_tool`
- [ ] 实现 `MCPAdapter`
- [ ] 将 MCP tool 转换为内部 `ToolSpec`
- [ ] 将 MCP 调用结果转换为 `ToolResult`
- [ ] 工具名使用 `mcp__server__tool`
- [ ] 接入 `ToolRegistry`
- [ ] 添加 builtin tool：`mcp_connect`
- [ ] 添加 builtin tool：`mcp_status`
- [ ] 实现 stdio transport 占位接口
- [ ] 编写 mock MCP 注册测试
- [ ] 编写 mock MCP 调用测试

## 验收

- [ ] `mcp_connect(mock)` 后 registry 出现 `mcp__mock__echo`
- [ ] `ToolDispatcher` 可以调用 `mcp__mock__echo`
- [ ] MCP 调用失败返回失败 `ToolResult`

