# tasks

## 目标

实现轻量级持久任务系统，用于跨 turn 保存计划、依赖和状态。

## 最小可交付

- `code_agent_harness/tasks/models.py`
- `code_agent_harness/tasks/store.py`
- `code_agent_harness/tasks/graph.py`

## Checklist

- [ ] 创建 `tasks/__init__.py`
- [ ] 定义 `Task`
- [ ] 定义任务状态：`pending`
- [ ] 定义任务状态：`in_progress`
- [ ] 定义任务状态：`blocked`
- [ ] 定义任务状态：`completed`
- [ ] 实现 `TaskStore`
- [ ] 默认存储到 `.harness/tasks/*.json`
- [ ] 支持 create
- [ ] 支持 get
- [ ] 支持 list
- [ ] 支持 update status
- [ ] 支持 owner 字段
- [ ] 支持 `blocked_by`
- [ ] 实现 `TaskGraph.can_start(task_id)`
- [ ] 依赖未完成时禁止进入 `in_progress`
- [ ] 状态变化写入 transcript event
- [ ] 添加 builtin tool：`task_create`
- [ ] 添加 builtin tool：`task_list`
- [ ] 添加 builtin tool：`task_update`
- [ ] `ContextManager` 注入任务摘要
- [ ] 编写 task store 测试
- [ ] 编写 dependency 测试

## 验收

- [ ] 可以创建任务并持久化到 `.harness/tasks/`
- [ ] blocked task 不能被切到 `in_progress`
- [ ] context 中能看到当前任务摘要

