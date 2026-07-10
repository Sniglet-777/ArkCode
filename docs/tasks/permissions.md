# permissions

## 目标

实现工具执行前的安全策略，覆盖路径、shell、网络和 MCP 工具调用风险。

## 最小可交付

- `code_agent_harness/permissions/policy.py`
- `code_agent_harness/permissions/path_policy.py`
- `code_agent_harness/permissions/shell_policy.py`
- `code_agent_harness/permissions/decisions.py`

## Checklist

- [ ] 创建 `permissions/__init__.py`
- [ ] 定义 `Decision`：`allow`、`deny`、`ask`
- [ ] 定义 `PolicyDecision`
- [ ] 实现 `PolicyEngine`
- [ ] 实现 `PathPolicy`
- [ ] 阻止 workspace 外写入
- [ ] 阻止写入 `.git/` 内部对象
- [ ] 阻止读取 `.env` 完整密钥
- [ ] 实现 `ShellPolicy`
- [ ] 阻断 `rm -rf /`
- [ ] 阻断 `shutdown`
- [ ] 阻断 `reboot`
- [ ] 对包安装命令返回 `ask`
- [ ] 对网络下载命令返回 `ask`
- [ ] `run_shell` 和 `background_run` 都经过 `ShellPolicy`
- [ ] 实现 MCP tool 白名单策略占位
- [ ] `ToolDispatcher` 执行前调用 `PolicyEngine`
- [ ] `ask` 决策交由 CLI approval handler
- [ ] 编写 path policy 测试
- [ ] 编写 shell policy 测试

## 验收

- [ ] workspace 外路径写入被 deny
- [ ] 危险 shell 命令被 deny
- [ ] 包安装类命令返回 ask
- [ ] 后台网络命令返回 ask
