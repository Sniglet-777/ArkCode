# config

## 目标

实现统一配置加载，覆盖 runtime、workspace、permissions、context、LLM provider。

## 最小可交付

- `code_agent_harness/config.py`
- `.env.example`
- `harness.toml.example`

## Checklist

- [ ] 定义 `HarnessConfig`
- [ ] 定义 `RuntimeConfig`
- [ ] 定义 `WorkspaceConfig`
- [ ] 定义 `PermissionConfig`
- [ ] 定义 `ContextConfig`
- [ ] 定义 `LLMConfig`
- [ ] 从环境变量读取 provider
- [ ] 从环境变量读取 model
- [ ] 从环境变量读取 API key
- [ ] 从 `harness.toml` 读取项目配置
- [ ] 环境变量覆盖 toml 配置
- [ ] 默认 workspace 为当前目录
- [ ] 默认 max turns 为 30
- [ ] 默认 shell 策略为 `ask`
- [ ] 默认 context limit 为 120000
- [ ] 配置错误输出明确字段名
- [ ] CLI 启动时加载配置
- [ ] 编写配置加载测试

## 验收

- [ ] 无 `harness.toml` 时可用默认配置启动
- [ ] `.env` 能覆盖 provider/model/API key
- [ ] 错误配置不会导致无信息崩溃

