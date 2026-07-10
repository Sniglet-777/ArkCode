# testing

## 目标

建立最小测试矩阵，证明 runtime 是工程而不是脚本集合。

## 最小可交付

- `tests/test_loop.py`
- `tests/test_context_manager.py`
- `tests/test_tool_dispatcher.py`
- `tests/test_permissions.py`
- `tests/test_hooks.py`
- `tests/test_background.py`
- `tests/test_mcp_adapter.py`
- `tests/test_repo_map.py`

## Checklist

- [ ] 配置 pytest
- [ ] 所有测试默认不调用真实 LLM API
- [ ] 所有测试默认不访问网络
- [ ] 使用 temp workspace 隔离文件读写
- [ ] `test_loop.py` 覆盖 fake LLM tool call loop
- [ ] `test_context_manager.py` 覆盖历史压缩
- [ ] `test_context_manager.py` 覆盖 background notification 注入
- [ ] `test_tool_dispatcher.py` 覆盖未知工具
- [ ] `test_tool_dispatcher.py` 覆盖工具异常
- [ ] `test_permissions.py` 覆盖路径越界
- [ ] `test_permissions.py` 覆盖危险 shell
- [ ] `test_hooks.py` 覆盖 hook 阻断
- [ ] `test_background.py` 覆盖 job 状态流转
- [ ] `test_mcp_adapter.py` 覆盖 mock MCP 注册和调用
- [ ] `test_repo_map.py` 覆盖 Python 符号提取
- [ ] CI 命令统一为 `pytest`
- [ ] 本地测试文档写入 README

## 验收

- [ ] `pytest` 全部通过
- [ ] 测试失败信息能定位到具体模块
- [ ] 测试不依赖 `.env`

