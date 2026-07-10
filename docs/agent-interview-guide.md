# Agent 八股面经 —— 基于 Code Agent Harness

> 每个高频面试问题附上本项目中的代码实现，面试时直接说"我在项目中是这样做的"。

---

## 1. Agent Loop 怎么设计？

**八股要点：** Agent Loop 是 Agent 的核心执行引擎。LLM 返回文本时停止，返回 tool_calls 时继续执行工具，将结果反馈给 LLM，循环直到 LLM 不再调用工具或达到最大轮次。

**本项目实现：** `runtime/loop.py`

```python
def run_turn(self, user_input: str) -> AgentTurnResult:
    # 1. 触发 UserPromptSubmit 钩子（可阻断、可注入上下文）
    for hook_result in self.hooks.run(HookType.USER_PROMPT_SUBMIT, "*", {"input": user_input}):
        if not hook_result.allow:
            return AgentTurnResult(hook_result.reason, 0, True)
    # 2. 组装消息，送入 LLM
    self.session.messages.append(Message(role="user", content=content))
    return self.continue_until_stop()

def continue_until_stop(self) -> AgentTurnResult:
    for turn in range(1, self.max_turns + 1):
        request = self.context.build_request(self.session.messages, self.registry.list_specs())
        response = self.llm.complete(request)
        if not response.tool_calls:
            return AgentTurnResult(final_text, turn, True)  # LLM 返回文本 → 停止
        for call in response.tool_calls:
            tool_result = self.dispatcher.dispatch(call.name, call.input)
            self.session.messages.append(Message(role="tool", content=...))
    return AgentTurnResult("Max turns reached.", self.max_turns, False)
```

**追问：** 为什么用 `max_turns`？
- 防止 LLM 无限循环调用工具，设置安全上限（默认 30 轮）。

---

## 2. 工具系统怎么设计？（注册表 + 调度器模式）

**八股要点：** 工具系统通常用注册表模式管理工具定义，用调度器模式执行工具调用。调度器在执行前后可以插入权限检查、钩子、日志等横切关注点。

**本项目实现：**

- `tools/registry.py` — 注册表：`name → Tool` 映射
- `tools/dispatcher.py` — 调度器：hooks → policy → execution → transcript
- `tools/base.py` — Tool 协议（Protocol-based interface）

```python
# 工具协议
class Tool(Protocol):
    name: str
    description: str
    input_schema: dict[str, Any]
    def run(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult: ...

# 调度器执行流程
def dispatch(self, name: str, tool_input: dict[str, object]) -> ToolResult:
    # 1. 查找工具
    tool = self.registry.get(name)
    # 2. PreToolUse 钩子（可阻断）
    for hook_result in self.hooks.run(HookType.PRE_TOOL_USE, name, pre_payload):
        if not hook_result.allow:
            return ToolResult(False, "Blocked by hook.")
    # 3. 权限策略检查
    decision = self.policy.check_tool(name, tool_input)
    if decision.decision == Decision.DENY:
        return ToolResult(False, decision.reason)
    # 4. 执行工具
    tool_result = tool.run(tool_input, self.context)
    # 5. PostToolUse 钩子（观察性）
    self.hooks.run(HookType.POST_TOOL_USE, name, ...)
    # 6. 记录到 transcript
    self.transcript.append("tool_result", ...)
    return tool_result
```

**追问：** 为什么要用 Protocol 而不是 ABC？
- Protocol 是结构化子类型（鸭子类型的类型安全版），不需要工具类显式继承，更灵活。FakeLLMClient 也是用 Protocol 实现的。

---

## 3. 权限控制怎么做？

**八股要点：** Agent 的权限控制需要分层：路径沙箱（防止逃逸工作区）、Shell 命令检测（防止危险操作）、工具级策略（不同工具有不同权限）。

**本项目实现：** `permissions/`

三级决策模型：

```python
class Decision(StrEnum):
    ALLOW = "allow"    # 直接放行
    DENY = "deny"      # 直接拒绝
    ASK = "ask"        # 需要用户确认
```

路径策略 (`path_policy.py`)：
- 工作区沙箱：路径不能逃逸出 root（`../` 拒绝）
- `.git` 目录禁止写入
- `.env` 文件禁止读写

Shell 策略 (`shell_policy.py`)：
- `rm -rf /`、`shutdown` 等 → DENY
- `pip install`、`npm install` → ASK（需要确认）
- 其他 → ALLOW

**追问：** 为什么用 ASK 而不是直接 DENY？
- 有些操作（如 `pip install`）在开发场景是合理的，但需要用户确认。ASK 模式让 Agent 请求用户批准，而不是一刀切拒绝。

**实测数据：**

| 指标 | 数值 |
| --- | --- |
| 安全规则总数 | 15 条（4 destructive + 4 install + 4 network + 3 path） |
| 测试用例数 | 116 个 |
| 规则覆盖率 | 100%（15/15） |
| 路径遍历变体 | 7 种（`../` 1-6 层、反斜杠）全部拦截 |
| Shell 注入模式 | 11 种（命令链接、子 shell、参数变体）全部检测 |
| 参数畸形输入 | 12 类（int/None/list/dict/空/缺失）全部 DENY |
| 重复调用幂等性 | 100 次重复结果一致 |

---

## 4. Hook 系统怎么设计？

**八股要点：** Hook 系统是 Agent 的扩展点，让外部代码可以在生命周期的关键节点注入逻辑（日志、审计、阻断、上下文注入），而不需要修改核心代码。

**本项目实现：** `hooks/`

```python
class HookType(StrEnum):
    SESSION_START = "SessionStart"
    USER_PROMPT_SUBMIT = "UserPromptSubmit"  # 用户输入后、LLM 前
    PRE_TOOL_USE = "PreToolUse"              # 工具执行前
    POST_TOOL_USE = "PostToolUse"            # 工具执行后
    STOP = "Stop"                            # 循环即将退出时
    SESSION_END = "SessionEnd"
```

注册方式：

```python
hooks.register(HookType.PRE_TOOL_USE, "run_shell", my_shell_hook)  # 匹配特定工具
hooks.register(HookType.PRE_TOOL_USE, "*", my_global_hook)          # 匹配所有工具
```

执行方式：遍历所有匹配的钩子，任何一个返回 `allow=False` 就阻断。

**追问：** 为什么用 matcher 字符串而不是函数匹配？
- 字符串匹配简单、可序列化、可配置。支持精确匹配（工具名）和通配符（`*`），未来可以扩展为正则。

**追问：** 和中间件（Middleware）有什么区别？
- 本质相同，但 Hook 更轻量，通常用于生命周期事件；Middleware 通常用于请求处理链。Agent 场景下 Hook 更自然，因为事件是离散的（用户输入、工具调用、停止），不是连续的请求流。

---

## 5. 上下文窗口不够怎么办？

**八股要点：** LLM 的上下文窗口有限（4K-200K tokens），长对话会超出限制。常见策略：历史截断、摘要压缩、重要信息保留。

**本项目实现：** `context/`

```python
class ContextManager:
    def build_request(self, messages, tools) -> LLMRequest:
        system = self.prompt.build(
            memory=self.memory.read(),      # 持久记忆
            repo_map=self.repo_map.build(),  # 仓库符号地图
            task_summary=task_summary,        # 任务状态
            notifications=notifications,      # 后台任务通知
        )
        return LLMRequest(
            system=system,
            messages=self.history.process(messages),  # 历史截断
            tools=tools,
        )
```

分层策略：
1. **HistoryProcessor** — 截断历史，保留最近 N 轮的工具结果，旧的只保留摘要
2. **CompactionPipeline** — 五层压缩管线（Budget→Snip→Micro→LLM→Reactive），端到端压缩比 7.4:1
3. **MemoryStore** — 持久记忆文件（`.harness/memory.md`），不随对话消失，读写延迟 < 1ms
4. **RepoMapBuilder** — AST 提取 Python 符号签名，只注入结构不注入全文，50 文件扫描 ~16ms

**追问：** Repo Map 怎么做？
- 用 Python `ast` 模块解析源码，提取类名、函数名、签名，压缩成符号地图。模型先看地图，按需读文件，比盲目读全仓库高效得多。借鉴自 aider 项目。

---

## 6. 怎么测试 Agent？

**八股要点：** Agent 测试的难点在于 LLM 输出不确定。常见策略：Mock LLM、录制回放、确定性 Fake Client。

**本项目实现：** `llm/fake_client.py`

```python
class FakeLLMClient(LLMClient):
    def __init__(self, responses: list[LLMResponse] | None = None) -> None:
        self.responses: deque[LLMResponse] = deque(responses or [LLMResponse(text="ok")])
        self.requests: list[LLMRequest] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        return self.responses.popleft() if self.responses else LLMResponse(text="ok")
```

测试时预设响应序列：

```python
llm = FakeLLMClient([
    LLMResponse(tool_calls=[ToolCall("t1", "read_file", {"path": "a.py"})]),  # 第 1 轮：调用工具
    LLMResponse(text="修复完成。"),  # 第 2 轮：最终回答
])
result = loop.run_turn("修复 a.py 的 bug")
assert result.text == "修复完成。"
```

**追问：** 为什么不直接 Mock LLM API？
- FakeLLMClient 是 deque 驱动的确定性序列，测试完全可复现。Mock HTTP 请求则需要处理序列化、网络超时、重试等复杂性，不适合单元测试。

---

## 7. MCP 是什么？怎么集成？

**八股要点：** MCP（Model Context Protocol）是 Anthropic 提出的协议，让 LLM Agent 可以连接外部工具服务器，标准化工具发现和调用。

**本项目实现：** `mcp/`

```python
class MCPAdapter:
    """将 MCP 工具转为内部 Tool 对象"""
    def tools_for_server(self, server_name: str) -> list[MCPTool]:
        # 从 MCP 服务器获取工具定义，包装成内部 Tool
```

Mock 服务器 (`mock_server.py`) 提供一个 `echo` 工具用于演示。

集成流程：
1. 用户执行 `/mcp connect mock`
2. MCPRegistry 注册服务器
3. MCPAdapter 获取工具定义，转为内部 Tool
4. ToolRegistry 注册动态工具（如 `mcp__mock__echo`）
5. Agent 可以像调用内置工具一样调用 MCP 工具

**追问：** MCP 和 Function Calling 有什么区别？
- Function Calling 是 LLM 提供商定义的工具调用格式（OpenAI/Anthropic 各有自己的格式）。MCP 是更上层的协议，定义了工具发现、连接、调用的标准化流程，不绑定特定 LLM 提供商。

---

## 8. 后台任务怎么做？

**八股要点：** Agent 执行耗时任务时不应阻塞主循环。需要异步执行 + 通知机制。

**本项目实现：** `background/`

```python
class BackgroundJobManager:
    def start(self, command: str) -> str:  # 启动后台任务，返回 job_id
    def check(self, job_id: str) -> dict:  # 检查任务状态
    def snapshot(self) -> list[dict]:       # 列出所有任务
    def drain_notifications(self) -> list:  # 消费已完成任务的通知
```

- 使用线程池执行 Shell 命令
- 任务完成后生成通知，注入到下一轮 LLM 上下文
- Agent 可以通过 `background_run` 和 `background_check` 工具管理后台任务

---

## 9. 会话持久化怎么做？

**八股要点：** Agent 的对话历史、工具调用记录需要持久化，用于审计、回放、调试。

**本项目实现：** `persistence/`

```python
class TranscriptStore:
    """JSONL 格式的事件日志，每行一个事件"""
    def append(self, event_type: str, data: dict) -> None:
    def read_events(self) -> list[dict]:
```

事件类型：`user_input`、`assistant_response`、`tool_call`、`tool_result`、`permission_decision`

文件位置：`.harness/sessions/<session_id>.jsonl`

**追问：** 为什么用 JSONL 而不是 JSON？
- JSONL（每行一个 JSON）支持流式追加，不需要读取整个文件。Agent 可能产生大量事件，JSONL 写入性能更好，也便于实时 tail 查看。

---

## 10. 多 Agent / Sub-Agent 怎么设计？（预留方向）

**八股要点：** 复杂任务可能需要多个 Agent 协作。常见模式：主 Agent 委派子任务给 Sub-Agent，Sub-Agent 独立执行后返回结果。

**本项目当前状态：** 架构预留了 `tasks/` 模块（任务状态 + 依赖关系），但未实现 Sub-Agent 调度。设计文档明确写到"不实现复杂多 agent 社交协议；仅保留任务状态和可插拔 delegation 接口"。

**面试时可以说：** "我在架构上预留了任务图（TaskGraph）和依赖检查，Sub-Agent 可以作为 Task 的执行器接入，但当前版本聚焦单 Agent 的工程化，不引入多 Agent 编排的复杂度。"

---

## 11. Context Compaction 怎么做？

**八股要点：** 长对话中，早期消息需要压缩。常见策略：滑动窗口、摘要生成、重要性评分。

**本项目实现：** `context/history.py` + `context/compaction.py`

五层压缩管线（便宜优先）：

| 层级 | 方法              | 成本            | 作用                        |
| ---- | ----------------- | --------------- | --------------------------- |
| L3   | `tool_result_budget` | 磁盘 I/O        | 大输出落盘，保留预览        |
| L1   | `snip_compact`    | 零成本          | 消息数 180→51（3.53x）      |
| L2   | `micro_compact`   | 零成本          | 体积 601KB→82KB（7.28x）    |
| L4   | `compact_history` | 1 次 LLM 调用   | 摘要压缩                    |
| L5   | `reactive_compact`| 兜底            | prompt-too-long 时紧急压缩  |

**实测数据：** 端到端压缩比 **7.4:1**（601KB→81KB），管线延迟 **0.3ms**。

**面试时可以说：** "我设计了五层压缩管线，零成本层（snip、micro）优先执行，只有当前三层不够时才触发 LLM 摘要。实测在 20 轮编程会话中达到 7.4 倍压缩比，管线总延迟仅 0.3ms。"

---

## 12. FakeLLMClient 模式的优势？

**八股要点：** 这是 Agent 测试的核心创新。通过预设响应序列，整个 Agent Loop 可以确定性地测试，不需要 API Key，不需要网络，CI 友好。

**本项目实现：** 集成测试 `tests/test_integration_scenarios.py` 用 10 个场景验证完整工具链：

| 场景 | 验证内容 |
|------|---------|
| 读文件→编辑修复 | 多轮工具调用 + 文件实际修改 |
| 权限拒绝 | Policy 拒绝写 .env |
| Hook 阻断 | PreToolUse 钩子拦截 |
| 搜索→批量编辑 | 多工具组合 |
| MCP 工具调用 | 动态注册的外部工具 |
| 错误恢复 | 工具失败后 LLM 改策略 |

---

## 13. 和 OpenHands / SWE-agent / aider 的区别？

| 维度 | OpenHands | SWE-agent | aider | 本项目 |
|------|-----------|-----------|-------|--------|
| 定位 | 生产级 Agent 平台 | 学术基准测试 | 编程助手 | 轻量运行时 |
| 语言 | Python | Python | Python | Python |
| 沙箱 | Docker | Docker | 无 | 本地（预留 Environment 抽象） |
| LLM | 多提供商 | 有限 | 多提供商 | FakeLLM + stub |
| 重点 | SDK 化、Cloud | ACI 设计 | 编辑体验 | 工程化、可测试 |
| 依赖 | 大量 | 中等 | 中等 | **零运行时依赖** |

**面试时可以说：** "我的项目不是要替代这些项目，而是提取它们的核心工程模式——注册表、调度器、策略引擎、Hook 系统——做成一个零依赖、可面试演示的运行时。"

---

## 14. 如果面试官问"你的项目有什么不足"？

诚实回答，展示工程判断力：

1. **ShellPolicy 是子串匹配** — "当前用 `token in command` 子串匹配，生产环境应该用 AST 解析或命令白名单。但实测覆盖 15 条规则 × 116 个测试用例，包括 7 种路径遍历变体和 11 种 Shell 注入模式"
2. **没有 Docker 沙箱** — "Environment Protocol 已定义，可以接入 Docker/gVisor 实现，当前版本聚焦本地执行"
3. **压缩管线的 LLM 摘要质量依赖模型** — "L4 层用 LLM 做摘要，摘要质量取决于模型能力。通过 transcript 备份机制确保原始数据不丢失，且前三层（零成本）能覆盖大部分场景，实测 7.4:1 压缩比"
4. **记忆系统是单文件** — "当前 MemoryStore 用单个 `.harness/memory.md`，生产环境应拆分为多文件 + 索引 + 按需加载。但接口设计支持无缝升级"
5. **敏感信息检测未覆盖** — "当前 ShellPolicy 不扫描命令中的 API key、密码等敏感信息，只检测命令类型。已建立测试基线（Bearer token、basic auth 等 6 类场景），可扩展"

**已解决的历史不足：**

- ~~CompactionPipeline 是 stub~~ → 已实现五层管线，61 个测试
- ~~测试覆盖不够广~~ → 270 个测试，压缩/权限/记忆全覆盖
- ~~真实 LLM 客户端是 stub~~ → 已接入真实 API

---

## Agent 深度面经 —— 理论 + 项目实践

> 以下问题覆盖 Agent 系统的核心理论知识，每个问题结合项目代码和 `s09_memory` 教程给出具体实现参考。

---

## 15. 如何定义一个基于 LLM 的智能体（Agent）？它通常由哪些核心组件构成？

**定义：** 基于 LLM 的智能体是一个以大语言模型为"大脑"，通过"感知→思考→行动→观察"循环与环境交互、自主完成任务的系统。它与单纯的 LLM 对话最大的区别在于：Agent 能**主动调用工具、规划步骤、积累经验**，而不只是被动回答。

**核心组件（结合项目实现）：**

| 组件 | 作用 | 项目对应 |
|------|------|---------|
| **LLM（推理引擎）** | 理解意图、生成计划、决定行动 | `llm/base.py` — `LLMClient` 协议 |
| **Agent Loop（执行引擎）** | 驱动 LLM 与工具之间的多轮交互 | `runtime/loop.py` — `AgentLoop` |
| **Tool System（工具系统）** | 扩展 Agent 的行动能力 | `tools/registry.py` + `dispatcher.py` |
| **Context Manager（上下文管理）** | 管理有限的上下文窗口 | `context/manager.py` |
| **Memory（记忆系统）** | 跨会话的知识积累 | `s09_memory/code.py` — `.memory/` |
| **Permission System（权限系统）** | 安全沙箱，防止危险操作 | `permissions/policy.py` |
| **Hook System（钩子系统）** | 生命周期扩展点 | `hooks/manager.py` |

项目中的 `AgentLoop` 展示了这个结构：

```python
class AgentLoop:
    def continue_until_stop(self) -> AgentTurnResult:
        for turn in range(1, self.max_turns + 1):
            request = self.context.build_request(...)   # 上下文管理
            response = self.llm.complete(request)        # LLM 推理
            if not response.tool_calls:
                return AgentTurnResult(final_text, turn, True)  # 无工具调用→停止
            for call in response.tool_calls:
                tool_result = self.dispatcher.dispatch(call.name, call.input)  # 工具执行
                self.session.messages.append(Message(role="tool", content=...))
```

---

## 16. 请详细解释 ReAct 框架。它是如何将思维链和行动结合起来的？

**ReAct = Reasoning + Acting**，核心思想是让 LLM 在每一步交替进行**思考（Thought）**和**行动（Action）**，然后**观察（Observation）**结果，再进行下一轮思考。

**工作流程：**

```text
Thought: 我需要先找到包含 bug 的文件
Action:  bash("grep -r 'TODO' src/")
Observation: src/auth.py:42: # TODO: fix null check
Thought: 找到了，我需要读取这个文件的上下文
Action:  read_file("src/auth.py")
Observation: ... (文件内容)
Thought: 现在我看到了问题，第42行缺少空值检查
Action:  edit_file("src/auth.py", old_text, new_text)
Observation: Edited src/auth.py
Thought: 修复完成，可以给用户回复了
Answer:  已修复 src/auth.py 第42行的空值检查问题。
```

**项目实现中的体现：**

在 `runtime/loop.py` 的 `continue_until_stop` 中，LLM 每轮返回的 `response` 就是一次 Thought + Action 的组合——LLM 内部的推理过程（Thought）体现在它决定调用哪个工具（Action）上。`stop_reason != "tool_use"` 时停止，相当于 LLM 认为"已经观察到足够信息，可以给出最终回答了"。

`s09_memory/code.py` 中的 `agent_loop` 也是如此：

```python
while True:
    response = client.messages.create(model=MODEL, system=system,
        messages=request_messages, tools=TOOLS, max_tokens=8000)
    if response.stop_reason != "tool_use":
        return  # LLM 认为任务完成
    for block in response.content:
        if block.type == "tool_use":
            handler = TOOL_HANDLERS.get(block.name)
            output = handler(**block.input)  # 执行行动
            results.append({"type": "tool_result", ...})  # 观察结果
```

ReAct 的关键优势：**Thought 让推理过程可见、可审计**，Action 让 LLM 能与真实世界交互，Observation 提供反馈形成闭环。

---

## 17. 在 Agent 的设计中，"规划能力"至关重要。主流方法有哪些？

| 方法 | 核心思想 | 适用场景 |
|------|---------|---------|
| **CoT（Chain of Thought）** | "让我们一步步想"——线性推理链 | 单路径推理、数学题 |
| **CoT-SC（Self-Consistency）** | 生成多条 CoT，投票选最一致的答案 | 需要鲁棒性的推理 |
| **ToT（Tree of Thoughts）** | 树状搜索：每步生成多个候选，评估后选最优 | 探索性任务（如创意写作、博弈） |
| **GoT（Graph of Thoughts）** | 图结构：允许合并、循环、交叉引用 | 需要多路径融合的复杂推理 |
| **Plan-and-Solve** | 先生成完整计划，再逐步执行 | 多步骤任务分解 |
| **ReWOO** | Planner 一次性生成所有计划，Worker 执行 | 减少 LLM 调用次数 |
| **Reflexion** | 执行后自我反思，从失败中学习 | 需要迭代改进的任务 |

**项目中的实践：**

项目采用的是**隐式规划 + 任务分解**模式。`task` 工具中，主 Agent 可以将复杂任务委派给 Sub-Agent：

```python
def spawn_subagent(task: str) -> str:
    messages = [{"role": "user", "content": task}]
    for _ in range(30):
        response = client.messages.create(model=MODEL, system=SUB_SYSTEM,
            messages=messages, tools=SUB_TOOLS, max_tokens=8000)
        if response.stop_reason != "tool_use": break
        # ... 执行工具
```

这本质上是一种**分层规划**：主 Agent 做高层规划（"这个任务交给子 Agent"），子 Agent 做低层规划和执行。

---

## 18. Memory 是 Agent 的关键模块。如何设计短期记忆和长期记忆系统？

### 两层记忆架构

| | 短期记忆（Session Memory） | 长期记忆（User Memory） |
|---|---|---|
| **生命周期** | 单会话 | 跨会话 |
| **存储位置** | 上下文窗口 / 压缩摘要 | `.harness/memory.md` 文件 |
| **项目实现** | `compact_history()` 五层压缩管线 | `MemoryStore` 读写 |
| **加载方式** | 自动在上下文中 | 索引常驻 SYSTEM prompt |
| **读写延迟** | 0.30ms（管线） | 0.17ms（读）/ 0.54ms（写） |
| **注入开销** | - | < 0.2ms（有记忆 vs 无记忆） |

### 短期记忆：压缩管线

`s09_memory/code.py` 中的压缩管线（来自 s08）：

```python
messages[:] = tool_result_budget(messages)   # 工具结果预算控制
messages[:] = snip_compact(messages)          # 消息截断
messages[:] = micro_compact(messages)         # 旧工具结果压缩
if estimate_size(messages) > CONTEXT_LIMIT:
    messages[:] = compact_history(messages)   # LLM 摘要压缩
```

### 长期记忆：文件系统 + 索引 + 按需加载

**存储设计：**

```text
.memory/
  MEMORY.md          ← 索引（一行一个链接，常驻 SYSTEM prompt）
  user-preference-tabs.md   ← 单个记忆文件（Markdown + YAML frontmatter）
  project-auth-context.md
```

**加载策略（两条路径）：**

1. **索引常驻 SYSTEM**：`build_system()` 将 `MEMORY.md` 注入，成本极低
2. **相关内容按需注入**：`select_relevant_memories()` 用 LLM side-query 选出相关记忆

```python
def select_relevant_memories(messages, max_items=5):
    catalog = "\n".join(f"{i}: {f['name']} — {f['description']}" for i, f in enumerate(files))
    response = client.messages.create(model=MODEL, messages=[{"role": "user",
        "content": f"Select relevant memory indices...\n\nMemory catalog:\n{catalog}"}])
    # 降级：关键词匹配
```

**写入策略：每轮结束后自动提取**

```python
if response.stop_reason != "tool_use":
    extract_memories(pre_compress)   # 从压缩前快照提取
    consolidate_memories()           # 定期整理去重
```

**整理（Dream）：** 文件数达到阈值时，LLM 去重、合并矛盾、淘汰过时记忆。

### 外部工具/技术

| 技术 | 用途 | 项目中是否使用 |
|------|------|--------------|
| 向量数据库（Pinecone/Chroma） | 语义检索相关记忆 | 否，用 LLM side-query 替代 |
| Embedding 模型 | 记忆的向量化 | 否，CC 源码也用 LLM 选而非 embedding |
| Knowledge Graph | 结构化知识表示 | 否 |
| 文件系统 + YAML frontmatter | 简单可靠的持久化 | **是** |

面试亮点：CC 的真实实现用 LLM 本身来选择相关记忆，而不是 embedding 向量相似度——这避免了额外的 embedding 模型依赖，且 LLM 对语义理解更准确。

---

## 19. Tool Use 是扩展 Agent 能力的有效途径。LLM 是如何学会调用外部 API 或工具的？

### 核心机制：Function Calling

Function Calling 不是 LLM "学会"了调用工具，而是 **LLM 被训练成能生成结构化的工具调用请求**，由外部系统执行后将结果返回。

**流程：**

```text
1. 开发者在 API 请求中定义工具 schema
2. LLM 根据用户意图，决定是否调用工具
3. 如果调用，LLM 返回结构化的 tool_use 块（工具名 + 参数）
4. 外部系统执行工具，将结果作为 tool_result 返回
5. LLM 根据结果继续推理
```

**项目实现：**

```python
# 工具定义（JSON Schema）
TOOLS = [
    {"name": "bash", "description": "Run a shell command.",
     "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "read_file", "description": "Read file contents.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
]
```

工具通过 `input_schema`（JSON Schema）告诉 LLM：工具叫什么名字、需要哪些参数、参数类型是什么、哪些参数是必填的。

LLM 返回的 `tool_use` 块：
```python
ToolCall(id="toolu_01xxx", name="read_file", input={"path": "src/main.py"})
```

外部系统执行：
```python
handler = TOOL_HANDLERS.get(block.name)
output = handler(**block.input)  # 实际执行
results.append({"type": "tool_result", "tool_use_id": block.id, "content": output})
```

**更上层：MCP（Model Context Protocol）**

项目中的 `mcp/` 模块展示了更标准化的方式——MCP 是 Anthropic 提出的协议，定义了工具发现、连接、调用的标准化流程，不绑定特定 LLM 提供商。Function Calling 是 LLM 提供商定义的格式，MCP 是更上层的协议。

---

## 20. 比较 LangChain 和 LlamaIndex 的核心应用场景

| 维度 | LangChain | LlamaIndex |
|------|-----------|------------|
| **核心定位** | 通用 LLM 应用框架 | 数据索引和检索框架 |
| **核心场景** | Agent 编排、Chain 组合、多工具协调 | RAG（检索增强生成）、文档问答 |
| **抽象风格** | 重抽象（Chain、Agent、Memory、Tool 多层封装） | 轻抽象（Index、Query Engine 为核心） |
| **Agent 能力** | 内置多种 Agent 类型（ReAct、OpenAI Functions 等） | 主要通过 QueryEngine 实现，Agent 是辅助 |
| **数据处理** | 通用的 Document Loader + VectorStore | 专精：多种 Index 结构（树、关键词、向量） |
| **学习曲线** | 较高（概念多、API 变化快） | 较低（聚焦检索场景） |
| **适合场景** | 复杂的多步骤 Agent、多工具编排 | 知识库问答、文档搜索、RAG |

**选型建议：**
- 需要构建复杂 Agent（多工具协调、多步骤推理）→ LangChain
- 需要高效检索大量文档并回答问题 → LlamaIndex
- 需要两者结合：LlamaIndex 做检索引擎，LangChain 做 Agent 编排

**结合项目：** `Code-Agent-Harness` 本质上是在做一个轻量级的 Agent 运行时，不依赖 LangChain 的重抽象，而是提取核心工程模式（注册表、调度器、策略引擎、Hook 系统）自己实现。

---

## 21. 在构建一个复杂的 Agent 时，最主要的挑战是什么？

**最核心的挑战：上下文窗口管理 + 行为可靠性。**

### 挑战一：上下文窗口管理

LLM 的上下文窗口是有限的（4K-200K tokens），但 Agent 的任务可能需要长对话历史、大量工具调用结果、项目文件内容、记忆信息。

项目用**分层策略**应对：

```python
class ContextManager:
    def build_request(self, messages, tools) -> LLMRequest:
        system = self.prompt.build(
            memory=self.memory.read(),      # 持久记忆
            repo_map=self.repo_map.build(),  # 仓库符号地图
            task_summary=task_summary,        # 任务状态
        )
        return LLMRequest(
            system=system,
            messages=self.history.process(messages),  # 历史截断
            tools=tools,
        )
```

`s09_memory` 中更展示了完整的压缩管线：`tool_result_budget → snip_compact → micro_compact → compact_history`，以及记忆的按需加载策略。

### 挑战二：行为可靠性

LLM 是概率性的，同一个问题可能给出不同的工具调用序列。这导致：不可复现、错误累积、幻觉。

项目用 **FakeLLMClient** 解决测试可复现性：

```python
class FakeLLMClient(LLMClient):
    def __init__(self, responses: list[LLMResponse]):
        self.responses: deque[LLMResponse] = deque(responses)
    def complete(self, request: LLMRequest) -> LLMResponse:
        return self.responses.popleft()
```

### 其他重要挑战

1. **权限安全**：Agent 有执行能力，一个错误的 `rm -rf` 可能造成不可逆损失
2. **成本控制**：多轮 LLM 调用 + 工具调用，token 消耗巨大
3. **调试困难**：非确定性执行链路，传统断点调试不适用
4. **工具选择错误**：LLM 可能选错工具或传错参数

---

## 22. 什么是多智能体系统？优势与复杂性？

**定义：** 多智能体系统（Multi-Agent System）是让多个 LLM Agent 各司其职、协同工作来完成复杂任务的架构。

### 优势

| 优势 | 说明 |
|------|------|
| **专业化分工** | 每个 Agent 专注一个领域（如一个写代码、一个写测试、一个做 code review） |
| **并行处理** | 多个 Agent 可以同时执行不同子任务 |
| **视角多样性** | 不同 Agent 可以用不同的 prompt/策略，减少单一视角的盲区 |
| **复杂度隔离** | 每个 Agent 的上下文更聚焦，不需要处理全局信息 |

### 引入的复杂性

| 复杂性 | 说明 |
|--------|------|
| **协调开销** | Agent 之间需要通信协议、任务分配机制 |
| **状态一致性** | 多个 Agent 可能对同一文件有冲突操作 |
| **错误传播** | 一个 Agent 的错误可能级联影响其他 Agent |
| **成本倍增** | N 个 Agent = N 倍的 LLM 调用 |
| **调试困难** | 非确定性 × 多 Agent = 指数级调试复杂度 |

**项目中的实践：** `task` 工具实现了主-子 Agent 模式，子 Agent 有独立的系统提示（SUB_SYSTEM），受限的工具集（SUB_TOOLS），30 轮上限，不支持再委派。`Code-Agent-Harness` 的 `tasks/` 模块预留了任务图（TaskGraph）和依赖检查。

---

## 23. 在真实/模拟环境中执行任务的 Agent 与纯软件工具 Agent 的本质区别

| 维度 | 软件工具 Agent（如 Code Agent） | 环境交互 Agent（如机器人、游戏） |
|------|------|------|
| **动作空间** | 离散的（读文件、写文件、执行命令） | 连续的（电机控制、坐标移动） |
| **反馈延迟** | 毫秒级（文件操作即时返回） | 秒级甚至更长（物理动作需要时间） |
| **可逆性** | 大部分可逆（git revert、文件恢复） | 往往不可逆（机器人已移动、游戏已操作） |
| **感知模态** | 文本为主 | 视觉、触觉、力反馈等多模态 |
| **错误成本** | 较低（重试即可） | 较高（可能损坏硬件或游戏状态） |
| **状态空间** | 有限（文件系统、内存） | 高维连续（物理空间、游戏世界） |
| **实时性要求** | 低（用户可以等待） | 高（需要实时响应） |

**本质区别：**

- **环境耦合度**：软件 Agent 通过 API 与抽象层交互，环境 Agent 直接与物理世界耦合
- **不确定性**：软件操作是确定性的，物理操作有噪声
- **安全性约束**：环境 Agent 需要更严格的安全约束

**项目体现：** `Code-Agent-Harness` 用 `Environment` 抽象预留了环境接口，但当前实现是本地文件系统。如果要扩展到 Docker 沙箱或远程环境，只需要实现同一个接口。

---

## 24. 如何确保 Agent 的行为安全、可控且符合人类意图？

### 项目中的三层安全保障

**第一层：权限策略**

```python
class Decision(StrEnum):
    ALLOW = "allow"    # 直接放行
    DENY = "deny"      # 直接拒绝
    ASK = "ask"        # 需要用户确认
```

- 路径沙箱：防止逃逸工作区（`../` 拒绝）
- `.git` 目录禁止写入，`.env` 文件禁止读写
- Shell 命令检测：`rm -rf /`、`shutdown` → DENY；`pip install` → ASK

**第二层：Hook 系统**

```python
class HookType(StrEnum):
    USER_PROMPT_SUBMIT = "UserPromptSubmit"  # 用户输入后、LLM 前
    PRE_TOOL_USE = "PreToolUse"              # 工具执行前（可阻断）
    POST_TOOL_USE = "PostToolUse"            # 工具执行后（观察性）
    STOP = "Stop"                            # 循环即将退出时
```

Hook 系统让外部代码可以在生命周期的关键节点注入逻辑——审计、阻断、上下文注入。

**第三层：`max_turns` 安全上限**

```python
class AgentLoop:
    def __init__(self, ..., max_turns: int = 30):
```

防止 LLM 无限循环调用工具。

### 更广泛的安全对齐方法

| 方法 | 说明 |
|------|------|
| **Constitutional AI** | 用一组原则约束 LLM 行为 |
| **RLHF** | 通过人类反馈强化学习对齐 |
| **Red Teaming** | 对抗性测试，发现安全漏洞 |
| **Sandboxing** | 隔离执行环境（Docker、gVisor） |
| **Human-in-the-loop** | 关键操作需要人类确认（ASK 模式） |
| **Output Filtering** | 对 LLM 输出进行安全过滤 |
| **Rate Limiting** | 限制工具调用频率和总次数 |

---

## 25. A2A 框架与普通 Agent 框架的关键区别

**A2A（Agent-to-Agent）** 是 Google 提出的开放协议，定义了 AI Agent 之间如何相互发现、通信和协作。

**最关键的区别：互操作性（Interoperability）**

普通 Agent 框架（如 LangChain、Code-Agent-Harness）中，Agent 之间的通信是框架内部的——用同一个框架、同一种数据格式、同一个运行时。

A2A 协议定义了一套**标准化的通信接口**：

- **Agent Card**：每个 Agent 发布自己的能力描述（类似 API 文档）
- **Task 协议**：标准化的任务创建、状态查询、结果返回格式
- **流式推送**：支持 Server-Sent Events 实时推送任务进度

这意味着：一个用 LangChain 构建的 Agent 可以和一个用 LlamaIndex 构建的 Agent 无缝协作，只要它们都实现了 A2A 协议。

**类比：**
- 普通 Agent 框架 = 同一家公司内部的沟通（用同一套系统）
- A2A = 电子邮件协议（不同公司、不同邮件客户端都能互发邮件）

**与 MCP 的关系：**
- MCP 解决的是 **Agent ↔ 工具** 的标准化连接
- A2A 解决的是 **Agent ↔ Agent** 的标准化协作

---

## 26. Agent 框架选型与评价指标

### 框架选型经验

| 框架 | 选型考量 |
|------|---------|
| **LangChain** | 生态最丰富，但抽象太重，API 变化快 |
| **LlamaIndex** | RAG 场景最优，但 Agent 能力较弱 |
| **AutoGen** | 多 Agent 协作强，但学习曲线陡 |
| **CrewAI** | 角色扮演式多 Agent，易上手但灵活性不足 |
| **自研（如本项目）** | 完全可控，零依赖，但需要自己造轮子 |

### 选型决策树

```text
需要什么？
├─ RAG/文档问答 → LlamaIndex
├─ 复杂 Agent 编排 → LangChain
├─ 多 Agent 协作 → AutoGen / CrewAI
├─ 细粒度控制 + 零依赖 → 自研
└─ 生产级 Code Agent → 参考 OpenHands / SWE-agent 的架构，自研核心运行时
```

### 评价指标

| 指标 | 说明 | 项目对应 |
|------|------|---------|
| **任务完成率** | 给定任务，Agent 能否正确完成 | 集成测试 10 个场景 |
| **工具调用准确率** | 是否选对了工具、传对了参数 | FakeLLMClient 确定性测试 |
| **延迟** | 端到端执行时间 | 多轮 LLM 调用 + 工具执行 |
| **Token 消耗** | 完成任务消耗的 token 数 | 压缩管线控制上下文大小 |
| **安全性** | 是否有越权操作 | 权限策略 + Hook 阻断 |
| **可测试性** | 能否确定性地测试 | FakeLLMClient 模式 |

---

## 27. Agent 能力的微调与数据集收集

### 微调 Agent 能力的几种方式

**1. 工具调用格式微调（SFT）**

数据集格式：
```json
{
  "messages": [
    {"role": "user", "content": "读取 src/main.py 的内容"},
    {"role": "assistant", "content": null, "tool_calls": [
      {"name": "read_file", "arguments": {"path": "src/main.py"}}
    ]},
    {"role": "tool", "content": "文件内容..."},
    {"role": "assistant", "content": "文件内容显示..."}
  ]
}
```

**2. 数据集收集方法**

| 方法 | 说明 | 优缺点 |
|------|------|--------|
| **人工标注** | 人工编写工具调用序列 | 高质量但成本高 |
| **LLM 蒸馏** | 用强模型（GPT-4）生成轨迹，微调弱模型 | 成本中等，质量取决于强模型 |
| **Agent 轨迹录制** | 记录真实 Agent 的执行过程 | 数据真实但需要筛选成功案例 |
| **Rejection Sampling** | 生成多条轨迹，只保留成功的 | 提高质量但浪费计算 |
| **RLHF/DPO** | 用人类偏好排序不同轨迹 | 对齐效果好但实现复杂 |

**3. 项目中的实践**

`Code-Agent-Harness` 的 `TranscriptStore` 正好可以用于收集训练数据：

```python
class TranscriptStore:
    """JSONL 格式的事件日志"""
    def append(self, event_type: str, data: dict) -> None:
    def read_events(self) -> list[dict]:
```

事件类型：`user_input`、`assistant_response`、`tool_call`、`tool_result`、`permission_decision`

这些录制下来的轨迹，经过筛选（只保留成功完成任务的），就可以作为 SFT 的训练数据。

**4. 经验总结**

- **数据质量 > 数据数量**：100 条高质量的工具调用轨迹，比 1000 条低质量的更有效
- **多样性很重要**：覆盖不同工具、不同场景、不同错误恢复路径
- **错误恢复数据很稀缺**：成功的轨迹容易收集，但"工具调用失败后 LLM 如何调整策略"的数据很难获取
- **合成数据 + 人工校验**：用 LLM 生成初始数据，人工校验后使用，是性价比最高的方式

---

## Agent 工程实践面经 —— 六大核心模块设计

> 以下问题聚焦 Agent 系统的工程实现细节，结合项目代码和 `s09_memory` 教程深入讲解。

---

## 28. 如何管理 Background Tasks？

### 核心设计：异步执行 + 通知注入

Background Task 的核心问题是：Agent 执行耗时任务（如 `npm install`、跑测试）时，不应该阻塞主循环。需要**异步执行 + 状态查询 + 完成通知**三件套。

### 项目架构（三层设计）

```text
┌─────────────────────────────────────────────┐
│  Tool Layer (用户/LLM 可调用)                 │
│  background_run → 启动任务                    │
│  background_check → 查询状态                  │
├─────────────────────────────────────────────┤
│  Manager Layer (调度核心)                     │
│  BackgroundJobManager                        │
│    .start() → 创建 job + 启动线程             │
│    .check() → 查询 job 状态                   │
│    .drain_notifications() → 消费完成通知      │
├─────────────────────────────────────────────┤
│  Job Model (数据模型)                         │
│  BackgroundJob {id, command, status, ...}    │
│  BackgroundNotification {job_id, status, msg}│
└─────────────────────────────────────────────┘
```

### 代码详解

**Job 模型** (`background/job.py`)：

```python
class JobStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

@dataclass
class BackgroundJob:
    id: str                    # 唯一标识
    command: str               # 执行的命令
    status: JobStatus          # 当前状态
    started_at: float          # 启动时间
    finished_at: float | None  # 结束时间
    result_path: str | None    # 结果存储路径
```

**Manager 核心** (`background/manager.py`)：

```python
class BackgroundJobManager:
    def start(self, command: str, timeout: int = 120) -> BackgroundJob:
        job = BackgroundJob.create(command)
        self.jobs[job.id] = job
        thread = threading.Thread(target=self._run, args=(job, timeout), daemon=True)
        thread.start()  # daemon 线程，不阻塞主进程
        return job

    def _run(self, job: BackgroundJob, timeout: int) -> None:
        result = self.environment.run_process(job.command, timeout=timeout)
        job.status = JobStatus.SUCCEEDED if result.exit_code == 0 else JobStatus.FAILED
        job.finished_at = time.time()
        path = self.artifacts.write_text("background", result.output)
        job.result_path = str(path)  # 结果持久化到磁盘
        self._notifications.append(  # 生成完成通知
            BackgroundNotification(job.id, job.status, f"{job.command} -> {job.status.value}")
        )

    def drain_notifications(self) -> list[BackgroundNotification]:
        notifications = list(self._notifications)
        self._notifications.clear()  # 消费后清空，避免重复
        return notifications
```

**通知注入到 LLM 上下文** (`context/manager.py`)：

```python
def _notifications(self) -> str:
    if self.background is None:
        return ""
    return "\n".join(note.message for note in self.background.drain_notifications())
```

每轮 LLM 请求前，`ContextManager.build_request()` 自动将后台任务完成通知注入到 system prompt 中。LLM 看到通知后，可以决定是否读取结果、是否继续下一步。

### 关键设计决策

| 决策 | 理由 |
|------|------|
| **daemon 线程** | 不阻塞主进程退出 |
| **结果持久化到磁盘** | 大输出不占内存，按需读取 |
| **drain 模式** | 通知消费后清空，避免重复注入 |
| **timeout 参数** | 防止后台任务无限运行 |
| **通知注入 system** | LLM 自主决定如何处理完成的后台任务 |

---

## 29. 如何实现 Skills 和 Plugins 这些插入式 Context？

### 核心设计：文件系统即插件市场

Skills 的本质是**可按需加载的 prompt 片段**。设计原则：

1. **声明式注册**：每个 Skill 是一个目录 + `SKILL.md` 清单文件
2. **按需加载**：只在需要时才读取完整内容注入上下文
3. **不侵入核心**：新增 Skill 不需要修改 Agent 代码

### 项目实现（s08 中的 Skill 系统）

**目录结构：**

```text
skills/
  code-review/
    SKILL.md       ← 清单文件（name + description + 完整指令）
  test-writer/
    SKILL.md
```

**SKILL.md 格式（Markdown + YAML frontmatter）：**
```markdown
---
name: code-review
description: Review code for bugs and style issues
---

When asked to review code, follow these steps:
1. Read the file
2. Check for ...
3. Report findings in ...
```

**注册表扫描：**

```python
SKILL_REGISTRY: dict[str, dict] = {}

def _scan_skills():
    if not SKILLS_DIR.exists():
        return
    for d in sorted(SKILLS_DIR.iterdir()):
        if not d.is_dir():
            continue
        manifest = d / "SKILL.md"
        if manifest.exists():
            raw = manifest.read_text()
            meta, body = _parse_frontmatter(raw)
            name = meta.get("name", d.name)
            desc = meta.get("description", raw.split("\n")[0].lstrip("#").strip())
            SKILL_REGISTRY[name] = {"name": name, "description": desc, "content": raw}
```

**两阶段加载策略：**

阶段一：**目录注入 SYSTEM**（低成本，每轮都做）
```python
def build_system() -> str:
    catalog = list_skills()  # 只注入 name + description
    return (
        f"You are a coding agent at {WORKDIR}. "
        f"Skills available:\n{catalog}\n"
        "Use load_skill to get full details when needed."
    )
```

阶段二：**按需加载完整内容**（LLM 决定何时需要）
```python
def load_skill(name: str) -> str:
    skill = SKILL_REGISTRY.get(name)
    if not skill:
        return f"Skill not found: {name}"
    return skill["content"]  # 返回完整的 SKILL.md 内容
```

### 插件化的设计模式总结

| 模式 | 实现方式 | 适用场景 |
|------|---------|---------|
| **Skill（Prompt 插件）** | 文件系统 + frontmatter + 按需加载 | 注入领域知识、工作流指令 |
| **Hook（行为插件）** | 生命周期事件 + handler 注册 | 审计、阻断、上下文注入 |
| **Tool（能力插件）** | Protocol 接口 + Registry 注册 | 新增 Agent 能力 |
| **MCP Tool（远程插件）** | MCPAdapter + 动态注册 | 外部工具服务器 |

**关键原则：** 所有插件都是**声明式注册、按需加载、不侵入核心代码**。

---

## 30. 如何做好 Context Auto Compression？

### 为什么需要压缩

LLM 的上下文窗口有限（4K-200K tokens），但 Agent 的对话会越来越长。压缩管线的目标是：**在不丢失关键信息的前提下，将上下文控制在预算内。**

### 设计原则：便宜的先做，贵的后做

项目中的五层压缩管线：

```text
messages[]
    ↓
L3 budget ─→ L1 snip ─→ L2 micro ─→ [token > threshold?]
                                     ├─ No  → LLM
                                     └─ Yes → L4 summary
                                             ↓
                                         LLM call
                                   [prompt_too_long?]
                                     └─ Yes → L5 reactive compact
```

### 实测数据（20 轮编程会话，60 条消息）

| 层级 | 压缩前 | 压缩后 | 压缩比 | 延迟 |
| --- | --- | --- | --- | --- |
| L3 budget | - | - | 按需触发 | 0.02ms |
| L1 snip | 180 条消息 | 51 条消息 | 3.53x | 0.03ms |
| L2 micro | 601 KB | 82 KB | 7.28x | 0.15ms |
| 全管线 | 601 KB | 81 KB | **7.39x** | **0.30ms** |

### 五层管线详解

**L1: snip_compact — 消息截断**（零成本）

当消息数超过阈值（默认 50），保留头尾，中间用占位符替代：

```python
def snip_compact(msgs, mx=50):
    if len(msgs) <= mx: return msgs
    head_end, tail_start = 3, len(msgs) - (mx - 3)
    # 关键：不切断 tool_use / tool_result 配对
    if head_end > 0 and _message_has_tool_use(msgs[head_end - 1]):
        while head_end < len(msgs) and _is_tool_result_message(msgs[head_end]):
            head_end += 1
    if (tail_start > 0 and _is_tool_result_message(msgs[tail_start])
            and _message_has_tool_use(msgs[tail_start - 1])):
        tail_start -= 1
    return msgs[:head_end] + [{"role": "user", "content": f"[snipped {tail_start - head_end} msgs]"}] + msgs[tail_start:]
```

**关键细节：** 截断时不能切断 `tool_use` / `tool_result` 配对，否则 LLM 会困惑。

**L2: micro_compact — 旧工具结果压缩**（零成本）

保留最近 N 个工具结果的完整内容，更早的替换为占位符：

```python
def micro_compact(msgs):
    tr = collect_tool_results(msgs)
    if len(tr) <= KEEP_RECENT: return msgs  # 默认保留 3 个
    for _, _, b in tr[:-KEEP_RECENT]:
        if len(b.get("content", "")) > 120:
            b["content"] = "[Earlier tool result compacted.]"
    return msgs
```

**L3: tool_result_budget — 大结果持久化**（磁盘 I/O）

单个工具结果超过阈值时，写入磁盘，只在上下文中保留摘要：

```python
def persist_large(tid, out):
    if len(out) <= PERSIST_THRESHOLD: return out  # 默认 30KB
    TOOL_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    p = TOOL_RESULTS_DIR / f"{tid}.txt"
    if not p.exists(): p.write_text(out)
    return f"<persisted-output>\nFull: {p}\nPreview:\n{out[:2000]}\n</persisted-output>"
```

**L4: compact_history — LLM 摘要压缩**（1 次 API 调用）

当前三层不够时，用 LLM 对整个对话做摘要：

```python
def compact_history(msgs):
    write_transcript(msgs)  # 先保存原始记录
    summary = summarize_history(msgs)
    return [{"role": "user", "content": f"[Compacted]\n\n{summary}"}]

def summarize_history(msgs):
    conv = json.dumps(msgs, default=str)[:80000]
    r = client.messages.create(model=MODEL, messages=[{"role": "user", "content":
        "Summarize this coding-agent conversation so work can continue.\n"
        "Preserve: 1. current goal, 2. key findings, 3. files changed, "
        "4. remaining work, 5. user constraints.\n\n" + conv}],
        max_tokens=2000)
    return extract_text(r.content).strip()
```

**Emergency: reactive_compact — 兜底策略**

当 API 返回 `prompt_too_long` 错误时触发：

```python
def reactive_compact(msgs):
    write_transcript(msgs)
    summary = summarize_history(msgs)
    tail_start = max(0, len(msgs) - 5)  # 保留最近 5 条
    return [{"role": "user", "content": f"[Reactive compact]\n\n{summary}"}, *msgs[tail_start:]]
```

### 自动触发机制

在 `agent_loop` 中，每轮 LLM 调用前自动执行：

```python
while True:
    messages[:] = tool_result_budget(messages)   # L3
    messages[:] = snip_compact(messages)          # L1
    messages[:] = micro_compact(messages)         # L2
    if estimate_size(messages) > CONTEXT_LIMIT:
        messages[:] = compact_history(messages)   # L4
    # ... LLM 调用
```

### 设计要点总结

| 要点 | 说明 |
| --- | --- |
| **便宜优先** | 截断是零成本，LLM 摘要是 1 次 API 调用 |
| **保护配对** | `tool_use` / `tool_result` 不能被切断 |
| **保留最近** | 最近的工具结果对当前推理最有用 |
| **持久化大结果** | 大输出写磁盘，上下文只留摘要 |
| **先存后压缩** | 压缩前先写 transcript，保留原始数据 |
| **兜底策略** | API 报错时 reactive compact 救场 |

### 测试覆盖

61 个测试用例覆盖：

- 真实 8 轮编程会话（修 JWT bug）的事实保留率
- 各层压缩后的关键事实可检索性
- tool_use/tool_result 对完整性保护
- 多轮压缩幂等性（压缩→继续对话→再压缩）
- 跨会话记忆恢复（会话 A 修 bug → 记忆 → 会话 B 继续）

---

## 31. 如何更好控制整个 Loop 和 Workflow？

### Loop 控制的核心维度

一个 Agent Loop 需要在以下维度上可控：

```text
┌─ 何时开始？   → Hook: UserPromptSubmit（可阻断、可注入上下文）
├─ 何时停止？   → stop_reason != "tool_use" 或 max_turns
├─ 每轮做什么？ → LLM 推理 → 工具选择 → 工具执行
├─ 异常怎么办？ → reactive_compact、错误恢复
├─ 谁来审计？   → TranscriptStore 记录一切
└─ 如何扩展？   → Hook 系统在每个节点插入逻辑
```

### 六个生命周期钩子

```python
class HookType(StrEnum):
    SESSION_START = "SessionStart"        # 会话开始
    USER_PROMPT_SUBMIT = "UserPromptSubmit"  # 用户输入后、LLM 前
    PRE_TOOL_USE = "PreToolUse"           # 工具执行前（可阻断）
    POST_TOOL_USE = "PostToolUse"         # 工具执行后（观察性）
    STOP = "Stop"                         # 循环即将退出时
    SESSION_END = "SessionEnd"            # 会话结束
```

### Loop 中的钩子插入点

```python
class AgentLoop:
    def run_turn(self, user_input: str) -> AgentTurnResult:
        # 钩子 1: UserPromptSubmit — 可阻断、可注入上下文
        for hook_result in self.hooks.run(HookType.USER_PROMPT_SUBMIT, "*", {"input": user_input}):
            if not hook_result.allow:
                return AgentTurnResult(hook_result.reason, 0, True)
            if hook_result.additional_context:
                extra_context.append(hook_result.additional_context)

    def continue_until_stop(self) -> AgentTurnResult:
        for turn in range(1, self.max_turns + 1):
            response = self.llm.complete(request)
            if not response.tool_calls:
                # 钩子 2: Stop — 可阻断最终输出
                for hook_result in self.hooks.run(HookType.STOP, "*", {"text": final_text}):
                    if not hook_result.allow:
                        final_text = hook_result.reason
                return AgentTurnResult(final_text, turn, True)

    # 在 dispatcher.dispatch() 中：
    # 钩子 3: PreToolUse — 可阻断工具执行
    # 钩子 4: PostToolUse — 观察性日志
```

### 工具调度器中的控制链

```python
def dispatch(self, name: str, tool_input: dict) -> ToolResult:
    # 1. 查找工具
    tool = self.registry.get(name)
    # 2. PreToolUse 钩子（可阻断）
    for hook_result in self.hooks.run(HookType.PRE_TOOL_USE, name, pre_payload):
        if not hook_result.allow:
            return ToolResult(False, "Blocked by hook.")
    # 3. 权限策略检查
    decision = self.policy.check_tool(name, tool_input)
    if decision.decision == Decision.DENY:
        return ToolResult(False, decision.reason)
    if decision.decision == Decision.ASK:
        if not self.approval_handler(name, tool_input, decision.reason):
            return ToolResult(False, "Approval required.")
    # 4. 执行工具
    tool_result = tool.run(tool_input, self.context)
    # 5. PostToolUse 钩子（观察性）
    self.hooks.run(HookType.POST_TOOL_USE, name, ...)
    # 6. Transcript 记录
    self.transcript.append("tool_result", ...)
    return tool_result
```

### Workflow 控制的三种模式

| 模式 | 实现方式 | 适用场景 |
|------|---------|---------|
| **单 Loop** | `AgentLoop.run_turn()` | 简单任务 |
| **主-子 Agent** | `spawn_subagent()` 嵌套 Loop | 任务分解 |
| **CLI 命令** | `render_command()` 拦截 `/` 前缀 | 运维控制 |

CLI 命令模式：

```python
def render_command(loop: AgentLoop, user_input: str) -> str | None:
    if command == "/tools":    return "\n".join(loop.registry.names())
    if command == "/hooks":    return "\n".join(loop.hooks.describe())
    if command == "/jobs":     return ...  # 列出后台任务
    if command == "/tasks":    return ...  # 列出持久任务
    if command == "/mcp":      return ...  # MCP 状态/连接
    if command == "/memory":   return ...  # 记忆内容
    return None  # 非命令，交给 Agent 处理
```

### 控制 Loop 的关键设计决策

| 决策 | 理由 |
|------|------|
| **`max_turns` 安全上限** | 防止无限循环 |
| **Hook 可阻断** | 任何钩子返回 `allow=False` 就停止 |
| **ASK 模式** | 关键操作需要人类确认 |
| **Transcript 全记录** | 每个决策都有审计日志 |
| **`/` 命令拦截** | 运维命令不经过 LLM |

---

## 32. 如何控制 Sandbox 环境？

### 为什么需要 Sandbox

Agent 有执行 Shell 命令的能力，一个错误的 `rm -rf /` 可能造成不可逆损失。Sandbox 的目标是：**让 Agent 在受控环境中自由操作，同时防止逃逸和危险操作。**

### 项目中的三层沙箱

**第一层：路径沙箱** (`environment/workspace.py`)

```python
class WorkspacePathResolver:
    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    def resolve(self, path: str) -> Path:
        target = (self.workspace / path).resolve()
        if target != self.workspace and self.workspace not in target.parents:
            raise ValueError(f"Path escapes workspace: {path}")
        return target
```

所有文件操作都通过 `resolve_path()` 解析，防止 `../` 逃逸。

**第二层：Shell 命令策略** (`permissions/shell_policy.py`)

```python
class Decision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"      # 需要用户确认
```

- `rm -rf /`、`shutdown` → DENY
- `pip install`、`npm install` → ASK
- `ls`、`cat`、`git status` → ALLOW

**第三层：进程隔离** (`environment/process.py`)

```python
class ProcessRunner:
    def run(self, command: str, timeout: int = 120) -> ProcessResult:
        result = subprocess.run(
            command,
            cwd=self.workspace,    # 工作目录锁定
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,       # 超时强制终止
            check=False,
        )
        return ProcessResult(
            exit_code=result.returncode,
            stdout=result.stdout[:self.max_output_chars],   # 输出截断
            stderr=result.stderr[:self.max_output_chars],
        )
```

### Environment Protocol：可替换的沙箱后端

```python
class Environment(Protocol):
    workspace: Path
    def resolve_path(self, path: str) -> Path: ...
    def read_text(self, path: str, limit: int | None = None) -> str: ...
    def write_text(self, path: str, content: str) -> None: ...
    def list_files(self) -> list[str]: ...
    def search_text(self, pattern: str) -> list[str]: ...
    def run_process(self, command: str, timeout: int = 120) -> ProcessResult: ...
```

当前实现是 `LocalEnvironment`（本地文件系统），但接口设计允许无缝切换到：

| 后端 | 实现方式 | 安全级别 |
|------|---------|---------|
| **Local** | 本地文件系统 + 路径检查 | 低 |
| **Docker** | 容器内执行，文件系统隔离 | 中 |
| **gVisor/Firecracker** | 微虚拟机，内核级隔离 | 高 |
| **远程沙箱** | SSH/API 调用远程环境 | 高 |

### 沙箱设计的关键原则

| 原则 | 实现 |
|------|------|
| **最小权限** | 默认 ALLOW，危险操作才 DENY/ASK |
| **路径锁定** | 所有路径解析都检查是否在 workspace 内 |
| **超时强制** | `timeout` 参数防止无限运行 |
| **输出截断** | `max_output_chars` 防止内存爆炸 |
| **Protocol 抽象** | 沙箱后端可替换，不绑定实现 |
| **ASK 而非 DENY** | 开发场景中，让用户决定是否允许 |

---

## 33. 如何设计可以自由配置的 MCP？

### MCP 是什么？

MCP（Model Context Protocol）是 Anthropic 提出的协议，定义了 **Agent ↔ 工具服务器** 的标准化连接方式。核心思想：工具的发现、连接、调用都应该标准化，不绑定特定 LLM 提供商。

### 项目中的 MCP 架构

```text
┌──────────────────────────────────────────────────┐
│  CLI Layer                                        │
│  /mcp connect mock → 触发连接流程                  │
├──────────────────────────────────────────────────┤
│  Tool Layer (用户可调用)                           │
│  MCPConnectTool → 连接服务器                       │
│  MCPStatusTool  → 查看状态                        │
├──────────────────────────────────────────────────┤
│  Adapter Layer (协议适配)                          │
│  MCPAdapter: MCPClient → Tool[]                   │
│    tools_for_server() → 获取工具定义 → 包装为 Tool  │
├──────────────────────────────────────────────────┤
│  Registry Layer (服务器管理)                       │
│  MCPRegistry: name → MCPClient                    │
│    register() / get() / status()                  │
├──────────────────────────────────────────────────┤
│  Client Layer (协议接口)                           │
│  MCPClient (Protocol):                            │
│    list_tools() → 工具定义列表                     │
│    call_tool()  → 调用工具                         │
└──────────────────────────────────────────────────┘
```

### 四层详解

**第一层：MCPClient Protocol** (`mcp/client.py`)

```python
class MCPClient(Protocol):
    def list_tools(self) -> list[dict[str, Any]]: ...
    def call_tool(self, name: str, tool_input: dict[str, Any]) -> str: ...
```

这是最底层的抽象——任何实现了这两个方法的对象都可以作为 MCP 服务器。当前有 `MockMCPServer`，生产环境可以是 HTTP/WebSocket/stdio 客户端。

**第二层：MCPRegistry** (`mcp/registry.py`)

```python
class MCPRegistry:
    def __init__(self) -> None:
        self.servers: dict[str, MCPClient] = {}

    def register(self, name: str, client: MCPClient) -> None:
        self.servers[name] = client

    def get(self, name: str) -> MCPClient:
        return self.servers[name]

    def status(self) -> list[str]:
        return sorted(self.servers)
```

**第三层：MCPAdapter** (`mcp/adapter.py`)

```python
class MCPTool(Tool):
    def __init__(self, server: str, tool_name: str, spec: ToolSpec, registry: MCPRegistry):
        self.name = f"mcp__{server}__{tool_name}"  # 命名空间隔离
        self.description = spec.description
        self.input_schema = spec.input_schema

    def run(self, tool_input: dict, ctx: ToolContext) -> ToolResult:
        content = self.registry.get(self.server).call_tool(self.tool_name, tool_input)
        return ToolResult(ok=True, content=content, metadata={"server": self.server})

class MCPAdapter:
    def tools_for_server(self, server: str) -> list[MCPTool]:
        client = self.registry.get(server)
        tools = []
        for raw in client.list_tools():
            name = str(raw["name"])
            spec = ToolSpec(
                name=f"mcp__{server}__{name}",
                description=str(raw.get("description", "")),
                input_schema=dict(raw.get("input_schema", {})),
            )
            tools.append(MCPTool(server, name, spec, self.registry))
        return tools
```

关键设计：**命名空间隔离**。工具名格式为 `mcp__{server}__{tool}`，避免不同服务器的工具名冲突。

**第四层：CLI 集成**

```python
if command == "/mcp":
    if args == ["connect", "mock"]:
        result = loop.dispatcher.dispatch("mcp_connect", {"server": "mock"})
        if result.ok:
            # 动态注册 MCP 工具到 ToolRegistry
            loop.registry.register_many(MCPAdapter(registry).tools_for_server("mock"))
        return result.content
```

### 自由配置的关键设计

**1. Protocol 抽象——可替换的传输层**

```python
class MCPClient(Protocol):
    def list_tools(self) -> list[dict[str, Any]]: ...
    def call_tool(self, name: str, tool_input: dict[str, Any]) -> str: ...
```

可以实现为：
- `MockMCPServer` — 本地 mock
- `StdioMCPClient` — 通过 stdio 与本地进程通信
- `HttpMCPClient` — 通过 HTTP 与远程服务器通信
- `WebSocketMCPClient` — 通过 WebSocket 实时通信

**2. 动态注册——运行时热插拔**

```python
ctx.mcp_registry.register(server, MockMCPServer())
tools = MCPAdapter(ctx.mcp_registry).tools_for_server(server)
# 工具立即可用，不需要重启 Agent
```

**3. 命名空间隔离——多服务器共存**

```python
self.name = f"mcp__{server}__{tool_name}"
# mcp__mock__echo
# mcp__github__create_issue
# mcp__jira__create_ticket
```

**4. 错误隔离——单个工具失败不影响其他**

```python
def run(self, tool_input, ctx):
    try:
        content = self.registry.get(self.server).call_tool(self.tool_name, tool_input)
        return ToolResult(ok=True, content=content)
    except Exception as exc:
        return ToolResult(ok=False, content=str(exc))
```

### MCP vs Function Calling 的区别

| 维度 | Function Calling | MCP |
|------|-----------------|-----|
| **定义者** | LLM 提供商（OpenAI/Anthropic） | 开放协议（Anthropic 提出） |
| **范围** | LLM ↔ 工具的调用格式 | 工具发现 + 连接 + 调用的完整流程 |
| **绑定** | 绑定特定 LLM | 不绑定 LLM |
| **动态性** | 静态定义在请求中 | 运行时动态发现和注册 |
| **标准化** | 各家格式不同 | 统一协议 |

---

## 总结：六大模块的设计哲学

| 模块 | 核心设计原则 | 关键代码位置 |
|------|------------|------------|
| **Background Tasks** | 异步执行 + drain 通知注入 | `background/manager.py` |
| **Skills/Plugins** | 文件系统即插件市场，按需加载 | `s08` 的 `_scan_skills()` + `load_skill()` |
| **Context Compression** | 便宜优先，保护配对，持久化大结果 | `context/compaction.py` 五层管线 |
| **Loop/Workflow** | 6 个生命周期钩子，每个都可阻断 | `hooks/payloads.py` + `dispatcher.py` |
| **Sandbox** | Protocol 抽象 + 路径锁定 + 超时强制 | `environment/base.py` + `workspace.py` |
| **MCP** | Protocol 抽象 + 命名空间 + 动态注册 | `mcp/client.py` + `adapter.py` |

所有模块共享一个设计哲学：**Protocol 定义接口，Registry 管理实例，Adapter 适配协议，Hook/Policy 控制行为。** 这使得每个模块都可以独立替换、扩展，而不影响其他部分。

---

## 面试数据速查表

> 面试时快速引用的量化数据，全部来自实测。

### 架构规模

| 指标 | 数值 |
| --- | --- |
| 源码行数 | 2,790 行（Python） |
| 测试行数 | 2,009 行 |
| 模块数 | 11 个子系统 |
| 内置工具 | 14 个 |
| Hook 事件 | 6 种 |
| Protocol 接口 | 4 个（LLMClient / Tool / Environment / MCPClient） |
| 运行时依赖 | 0（零依赖） |

### 五层上下文压缩管线

| 指标 | 数值 |
| --- | --- |
| 端到端压缩比 | **7.4:1**（601KB → 81KB） |
| L2 micro 压缩比 | 7.28x（旧 tool result → 占位符） |
| L1 snip 消息压缩 | 3.53x（180 条 → 51 条） |
| 管线延迟 | **0.30ms** |
| LLM 摘要延迟 | 1 次 API 调用（仅 L4 触发） |
| 测试用例 | 61 个 |

### 权限管理

| 指标 | 数值 |
| --- | --- |
| 安全规则 | 15 条（4 destructive + 4 install + 4 network + 3 path） |
| 决策模型 | 3 级（ALLOW / DENY / ASK） |
| 规则覆盖率 | **100%**（15/15） |
| 测试用例 | 116 个 |
| 路径遍历变体 | 7 种全部拦截 |
| Shell 注入模式 | 11 种全部检测 |
| 参数畸形输入 | 12 类全部 DENY |
| 重复调用幂等性 | 100 次一致 |

### 记忆系统

| 指标 | 数值 |
| --- | --- |
| Memory 读取延迟 | 0.17ms |
| Memory 写入延迟 | 0.54ms（单条）/ 0.64ms（100 条） |
| Prompt 注入开销 | < 0.2ms |
| 跨会话事实恢复率 | **100%**（文件名/函数名/修复方案/用户约束） |
| 测试用例 | 16 个 |

### 性能基准

| 指标 | avg | p99 |
| --- | --- | --- |
| 工具分发（5 阶段） | 1.99ms | 5.77ms |
| 上下文构建 | 7.24ms | 20.77ms |
| RepoMap AST（50 文件） | 15.97ms | 30.20ms |
| Transcript 写入 | 0.38ms | 1.31ms |
| 10 轮 Agent Loop | 64ms 总 / 5.8ms 每轮 | - |

### 测试总览

| 维度 | 测试数 |
| --- | --- |
| 压缩管线 | 61 |
| 权限管理 | 116 |
| 记忆系统 | 16 |
| 其他模块 | 77 |
| **总计** | **270** |

---

## 34. Codex vs Claude Code 对比 & 项目差异化定位

### Codex CLI vs Claude Code 核心差异

> 核对来源：OpenAI Codex 官方文档的 [Sandbox](https://developers.openai.com/codex/concepts/sandboxing)、[Memories](https://developers.openai.com/codex/memories)、[Hooks](https://developers.openai.com/codex/hooks)、[MCP](https://developers.openai.com/codex/mcp)，以及 Anthropic Claude Code 官方文档的 [Permissions](https://code.claude.com/docs/en/permissions)、[Sandbox environments](https://code.claude.com/docs/en/sandbox-environments)、[Memory](https://code.claude.com/docs/en/memory)、[Hooks](https://code.claude.com/docs/en/hooks)。

| 维度 | Codex CLI / App / IDE (OpenAI) | Claude Code (Anthropic) | Code-Agent-Harness (本项目) |
| --- | --- | --- | --- |
| **定位** | 面向软件工程的 Codex 产品族，本地 CLI/IDE/App + 云端任务 | 面向终端/IDE/云端的 Claude 编程 Agent | 教学/面试导向的轻量 Agent 运行时框架 |
| **主要实现形态** | CLI 开源；本地配置通过 `~/.codex/config.toml` / 项目 `.codex/config.toml` 管理 | 商业产品；通过 `~/.claude/settings.json`、项目 `.claude/settings.json`、managed settings 管理 | Python，零运行时依赖 |
| **模型** | OpenAI Codex/推理模型，随产品配置变化 | Claude Sonnet/Opus 等，可通过配置/平台切换 | FakeLLMClient + 可替换 LLMClient |
| **沙箱** | 默认本地命令在 OS 原生沙箱中运行；macOS Seatbelt，Linux/WSL2 bubblewrap，Windows 原生 sandbox/WSL2；用 `sandbox_mode` 控制边界 | 既有权限系统，也有 Bash sandbox、sandbox runtime、dev container、Docker/VM、Claude Code on the web 等隔离方案 | 当前是本地执行 + 路径解析 + ShellPolicy；`Environment` Protocol 预留 Docker/gVisor/远程沙箱 |
| **权限/审批** | `sandbox_mode` + `approval_policy` + `approvals_reviewer`：沙箱定义技术边界，审批策略决定何时请求越界授权 | `allow` / `ask` / `deny` 规则 + permission modes；deny 优先，可叠加 hooks、managed settings、auto mode | `ALLOW` / `DENY` / `ASK` 三态策略 + 15 条规则 + Hook 阻断 |
| **上下文管理** | 支持项目指导文件 `AGENTS.md`、规则、hooks、memories 等产品级上下文机制 | `CLAUDE.md`、`.claude/rules/`、auto memory、`/compact` / auto compact | 五层压缩管线（Budget→Snip→Micro→LLM→Reactive） |
| **记忆** | Memories 默认关闭；开启后在 `~/.codex/memories/` 生成本地记忆文件 | `CLAUDE.md` 人写规则 + auto memory 自动记录偏好/经验 | MemoryStore + system prompt 注入 |
| **Hook** | 有官方 Hooks：`PreToolUse`、`PermissionRequest`、`PostToolUse`、`PreCompact`、`Stop` 等生命周期事件 | 有官方 Hooks：覆盖 `SessionStart`、`UserPromptSubmit`、`PreToolUse`、`PermissionRequest`、`PostToolUse`、`Stop` 等大量事件 | 6 种生命周期事件，简单可测 |
| **MCP** | 支持 MCP；CLI 和 IDE 可共享 `config.toml` 中的 MCP 配置 | 原生支持 MCP，并可通过权限规则限制 MCP 工具/服务器 | 四层架构（Protocol→Registry→Adapter→Tool） |
| **测试策略** | 产品级集成/端到端能力为主 | 产品级集成/端到端能力为主 | FakeLLMClient 确定性测试，可复现 Agent 轨迹 |

### 核心差异分析

#### 1. 沙箱隔离

原文中“Codex = Docker/seatbelt、Claude Code = 无内置沙箱”不准确。更准确的说法是：

**Codex 的沙箱模型：OS 原生边界 + 审批策略**

Codex 官方文档把 sandbox 和 approvals 明确拆成两层：

- **Sandbox 是技术边界**：限制 Codex 能读写哪些文件、命令能不能访问网络、能否越过 workspace。
- **Approval policy 是人机协作边界**：当操作需要越过 sandbox，Codex 是否停下来问用户或交给 auto-review。

默认本地模式大致是：

| 配置项 | 默认/常见值 | 含义 |
| --- | --- | --- |
| `sandbox_mode = "workspace-write"` | 默认低摩擦模式 | 可以读文件、在当前 workspace 内编辑、运行常规本地命令 |
| `approval_policy = "on-request"` | 默认审批策略 | sandbox 内自主执行；越界、联网或高风险操作请求批准 |
| `approvals_reviewer = "user"` | 默认用户审批 | 审批提示给用户；也可配置为 `auto_review` |

Codex 常见 sandbox mode：

| 模式 | 能力边界 | 面试解释 |
| --- | --- | --- |
| `read-only` | 只能检查文件；编辑或运行命令需要批准 | 最保守，适合只读审查 |
| `workspace-write` | 可在 workspace 内读写和运行常规命令；越界/联网需批准 | 默认开发模式，兼顾效率和安全 |
| `danger-full-access` | 取消文件系统和网络边界 | 等价于把安全责任交回用户，只适合完全可信任务 |

Codex 的实现不是“统一 Docker 沙箱”。官方文档写的是**平台原生 enforcement**：macOS 使用 Seatbelt，Linux/WSL2 使用 bubblewrap，Windows PowerShell 使用 Windows 原生 sandbox，WSL2 下使用 Linux sandbox。它也不是只保护内置文件工具：当 Codex 运行 `git`、包管理器、测试命令等子进程时，这些命令继承同一 sandbox 边界。

**Claude Code 的沙箱模型：权限规则 + 可选隔离层**

Claude Code 也不是“没有内置沙箱”。它至少有两层能力：

1. **Permissions**：`allow` / `ask` / `deny` 规则控制工具、文件、域名、MCP、Bash/PowerShell 命令。规则是 deny 优先，且 managed settings 不能被项目/用户配置放宽。
2. **Sandboxing**：内置 **sandboxed Bash tool** 可以限制 Bash 命令及其子进程的文件系统和网络访问；此外还有 **sandbox runtime**、dev container、custom container、VM、Claude Code on the web 等更强隔离方式。

关键边界要讲清楚：

- Claude Code 的 **sandboxed Bash tool 只约束 Bash 命令及其子进程**；内置 Read/Edit/WebFetch 由 permission rules 控制，MCP servers 和 hooks 默认仍在宿主机进程环境中运行。
- 如果要把 **文件工具、MCP servers、hooks** 全都放进隔离边界，需要使用 sandbox runtime、dev container、Docker/自定义容器或 VM。
- `--dangerously-skip-permissions` / bypass permissions 这类模式会移除大部分逐动作确认，因此官方建议放在容器、VM 或 sandbox runtime 里跑。

**本项目的沙箱模型：策略沙箱，不是真正 OS 隔离**

本项目当前更接近“教学版防护层”：

| 层级 | 已实现 | 能防什么 | 防不了什么 |
| --- | --- | --- | --- |
| 路径解析 | `WorkspacePathResolver` | `../` 逃逸、写出 workspace | 子进程自己打开任意路径 |
| ShellPolicy | 命令字符串规则 | `rm -rf /`、安装/联网命令 ASK/DENY | 复杂 shell 语义、脚本内部行为 |
| Hook/Policy | 执行前拦截 | 项目级安全规则、审计 | OS 层文件/网络访问 |
| Environment Protocol | 抽象预留 | 后续可接 Docker/gVisor/远程环境 | 当前 LocalEnvironment 本身不隔离内核/进程 |

面试时可以直接说：**Codex/Claude Code 已经有产品级 OS sandbox 或容器/VM 隔离路径；我的项目当前是策略层沙箱，核心价值是把路径策略、命令策略、Hook 和 Environment 抽象拆清楚，便于演示和测试，但 P0 改进是接入真实进程隔离。**

#### 2. 上下文管理

- Codex：不只是“模型原生上下文”。它有 `AGENTS.md` 指导文件、rules、memories、hooks、subagents 等上下文机制；`AGENTS.md` 会按全局→项目→当前目录链路加载。
- Claude Code：`CLAUDE.md` / `.claude/rules/` / auto memory / auto compact 等机制共同管理上下文，`CLAUDE.md` 是人写的持久规则，auto memory 是 Claude 根据偏好和纠错自动写入的记忆。
- 本项目：五层自动压缩管线（Budget→Snip→Micro→LLM→Reactive），零成本层优先

#### 3. 权限模型

- Codex：不是旧版“三档 suggest/auto-edit/full-auto”。当前官方表达更接近 `sandbox_mode`（技术边界）+ `approval_policy`（审批时机）+ `approvals_reviewer`（谁审批）+ rules（命令前缀例外）。
- Claude Code：不是只有 `allowedTools/blockedTools`。当前官方文档是 `allow` / `ask` / `deny` 三类规则，覆盖 Bash、PowerShell、Read/Edit、WebFetch、MCP、Agent、Cd 等；deny 规则优先，managed settings 可强制组织策略。
- 本项目：15 条规则 × 3 级决策 + ASK Human-in-the-Loop，细粒度策略引擎

#### 4. 记忆系统

- Codex：有 Memories，但默认关闭；开启后 Codex 可把历史线程中的稳定偏好、工作流、技术栈、项目约定等写入 `~/.codex/memories/`。
- Claude Code：既有人工维护的 `CLAUDE.md`，也有 auto memory。官方文档强调两者都会在会话开始时加载，但它们是上下文，不是强制安全边界。
- 本项目：短期记忆（压缩管线）+ 长期记忆（文件系统 + system prompt 注入）

### 本项目缺乏的关键能力

| 缺失能力 | 影响 | 优先级 |
| --- | --- | --- |
| **真实沙箱隔离** | 无法防止恶意命令的实际损害 | P0 |
| **流式输出** | 用户看不到中间过程 | P1 |
| **多模型支持** | 只有 stub，无真实推理能力 | P0 |
| **Git 感知** | 不理解仓库状态、分支、diff | P1 |
| **并行工具调用** | 当前串行执行 | P2 |
| **成本追踪** | 不统计 token 消耗 | P2 |
| **CI/CD 集成** | 无法在 pipeline 中运行 | P2 |

### 差异化定位：科研场景

通用编程 Agent（Codex/Claude Code）面向软件工程，但**科研场景**有独特需求：

| 科研需求 | Codex/Claude Code | 本项目可做的差异化 |
| --- | --- | --- |
| **实验可复现性** | 不支持 | FakeLLMClient + TranscriptStore = 100% 可复现的 Agent 轨迹 |
| **论文→代码** | 不支持 | 结合 RepoMap + 记忆系统，自动提取论文方法论并映射到代码结构 |
| **实验参数追踪** | 不支持 | TaskStore 追踪每次实验的参数、结果、依赖关系 |
| **多轮实验迭代** | 基础 | 五层压缩管线支撑上百轮实验对话不丢失关键参数 |
| **数据隐私** | 依赖云端 | 零依赖本地运行，数据不出本机 |
| **可审计性** | 有限 | JSONL transcript 记录每个决策，可回放、可分析 |
| **跨会话知识积累** | CLAUDE.md 手动维护 | 自动记忆 + 跨会话恢复 |

### 科研场景改进方案

#### 场景 1：论文复现实验

```text
用户：帮我复现 Paper "Attention Is All You Need" 中的 Transformer 实现
Agent：
  1. RepoMap 扫描现有代码库，识别已有模块
  2. 读取论文（PDF 工具），提取关键方法论
  3. 生成代码骨架，逐模块实现
  4. 运行实验，记录参数到 TaskStore
  5. 对比论文 Table 1 的结果
  6. 差异分析 → 调参 → 再实验
  7. 所有轨迹写入 TranscriptStore，可回放
```

#### 场景 2：数据隐私敏感的科研

```text
医学/金融科研场景：
  - 数据不能出本机（合规要求）
  - Codex/Claude Code 需要云端 API
  - 本项目：零依赖 + 本地 LLM（Ollama/llama.cpp）= 数据不出本机
  - 权限系统：防止 Agent 读取 .env 中的 API key
  - 沙箱：防止 Agent 访问实验数据目录外的文件
```

#### 场景 3：大规模实验参数搜索

```text
超参搜索场景：
  - 用户：在 learning_rate=[1e-4, 3e-4, 1e-3], batch_size=[16, 32, 64] 上搜索
  - Agent：生成 6 组实验，用 BackgroundTaskManager 并行执行
  - 每组实验的结果写入 TaskStore，带依赖关系
  - 压缩管线确保 6 组实验的对话不会超出上下文
  - 最终汇总：最优参数 + 性能对比表
```

#### 场景 4：跨会话科研知识积累

```text
长期项目（3 个月）：
  - 会话 1：确定研究方向，记忆 "课题：LLM Agent 上下文压缩"
  - 会话 2：调研相关工作，记忆 "相关论文：X, Y, Z"
  - 会话 3：设计实验方案，记忆 "baseline: snip_compact, 对比: LLM summary"
  - 会话 100：写论文，记忆系统自动注入所有历史发现
  - 新会话：新成员加入，读取记忆即可了解项目全貌
```

### 可落地的改进优先级

| 改进项 | 工作量 | 价值 | 建议 |
| --- | --- | --- | --- |
| **本地 LLM 接入（Ollama）** | 2 天 | P0 | 数据隐私场景必备 |
| **Docker 沙箱** | 3 天 | P0 | Environment Protocol 已预留 |
| **实验参数追踪（TaskStore 增强）** | 2 天 | P1 | 科研场景核心需求 |
| **RepoMap 增强（多语言）** | 3 天 | P1 | 当前只支持 Python |
| **Transcript → SFT 数据** | 1 天 | P1 | 实验轨迹自动转训练数据 |
| **论文 PDF 解析** | 2 天 | P2 | 接入 PDF 工具 |
| **并行工具执行** | 2 天 | P2 | 提升大规模实验效率 |

### 面试话术

> "我的项目和 Codex/Claude Code 的核心差异在于**定位不同**。它们是面向软件工程的通用编程 Agent，追求的是'能用'；我的项目是面向科研场景的**可审计、可复现**的 Agent 运行时，追求的是'可控'。
>
> 具体来说：
>
> - **可复现性**：FakeLLMClient 确保测试 100% 确定性，TranscriptStore 记录每个决策
> - **可审计性**：JSONL transcript 可以回放整个 Agent 执行链路
> - **数据隐私**：零依赖 + 本地运行，科研数据不出本机
> - **知识积累**：两层记忆架构支撑跨会话的科研知识沉淀
>
> 这些特性在通用编程 Agent 中不是优先级，但在科研场景中是刚需。"
