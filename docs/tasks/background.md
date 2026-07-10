# background

## 目标

实现长任务后台执行，让 agent loop 不被测试、构建、扫描等命令阻塞。

## 最小可交付

- `code_agent_harness/background/manager.py`
- `code_agent_harness/background/job.py`
- `code_agent_harness/background/notifications.py`

## Checklist

- [ ] 创建 `background/__init__.py`
- [ ] 定义 `JobStatus`
- [ ] 定义 `BackgroundJob`
- [ ] 定义 `BackgroundNotification`
- [ ] 实现 `BackgroundJobManager`
- [ ] 支持启动后台 shell job
- [ ] 支持查询 job 状态
- [ ] 支持取消 job 占位
- [ ] job 输出写入 `.harness/artifacts/background/`
- [ ] job metadata 写入 `.harness/jobs/`
- [ ] job 完成后生成 notification
- [ ] `ContextManager` 可读取 pending notifications
- [ ] notification 注入后标记 consumed
- [ ] 添加 builtin tool：`background_run`
- [ ] 添加 builtin tool：`background_check`
- [ ] CLI 添加 `/jobs`
- [ ] 编写后台任务完成测试
- [ ] 编写 notification 注入测试

## 验收

- [ ] `background_run` 立即返回 job id
- [ ] job 完成后下一轮 context 包含完成通知
- [ ] 大输出保存在 artifact，不直接塞入 context

