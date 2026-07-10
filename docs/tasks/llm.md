# llm

## 目标

抽象模型供应商，使 runtime 不依赖 Anthropic 或 OpenAI 的具体 SDK。

## 最小可交付

- `code_agent_harness/llm/base.py`
- `code_agent_harness/llm/anthropic_client.py`
- `code_agent_harness/llm/openai_client.py`
- `code_agent_harness/llm/fake_client.py`

## Checklist

- [ ] 创建 `llm/__init__.py`
- [ ] 定义 `Message`
- [ ] 定义 `ToolSpec`
- [ ] 定义 `ToolCall`
- [ ] 定义 `LLMRequest`
- [ ] 定义 `LLMResponse`
- [ ] 定义 `LLMClient` Protocol
- [ ] 实现 `FakeLLMClient`
- [ ] `FakeLLMClient` 支持预置 response 队列
- [ ] `FakeLLMClient` 支持记录收到的 requests
- [ ] 实现 `AnthropicClient` 基础适配
- [ ] 实现 `OpenAIClient` 基础适配
- [ ] 将内部 tool schema 转换为 provider schema
- [ ] 将 provider tool call 转换为内部 `ToolCall`
- [ ] LLM 错误统一转换为 runtime 可识别异常
- [ ] 编写 fake client 单元测试

## 验收

- [ ] 不调用真实 API 也能测试 agent loop
- [ ] Anthropic/OpenAI 实现可以延迟到集成阶段，但接口必须稳定

