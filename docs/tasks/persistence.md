# persistence

## 目标

实现 transcript、artifact、JSON 状态存储，支持调试、测试和面试演示复盘。

## 最小可交付

- `code_agent_harness/persistence/transcript.py`
- `code_agent_harness/persistence/artifact_store.py`
- `code_agent_harness/persistence/json_store.py`

## Checklist

- [ ] 创建 `persistence/__init__.py`
- [ ] 定义 `TranscriptEvent`
- [ ] 实现 `TranscriptStore`
- [ ] transcript 默认写入 `.harness/sessions/<session_id>.jsonl`
- [ ] 支持追加 event
- [ ] 支持读取 session events
- [ ] 实现 `ArtifactStore`
- [ ] tool result artifact 写入 `.harness/artifacts/tool-results/`
- [ ] background artifact 写入 `.harness/artifacts/background/`
- [ ] 实现 `JsonStore`
- [ ] JsonStore 支持 atomic write
- [ ] JsonStore 支持 list records
- [ ] runtime 事件写入 transcript
- [ ] tool call 写入 transcript
- [ ] tool result 写入 transcript
- [ ] permission decision 写入 transcript
- [ ] hook result 写入 transcript
- [ ] 编写 transcript store 测试
- [ ] 编写 artifact store 测试

## 验收

- [ ] 每次 session 有独立 jsonl 文件
- [ ] 超长 tool result 可以保存 artifact 并返回 artifact path
- [ ] transcript 可用于复盘完整 turn 流程

