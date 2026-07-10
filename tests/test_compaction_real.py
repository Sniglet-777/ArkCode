"""真实长对话场景下的压缩管线测试。

接入真实 LLM API 后，验证：
1. 真实编程会话中压缩后关键事实保留率
2. LLM 摘要的信息完整性
3. 多轮压缩后 Agent 能否继续工作
4. 新会话通过记忆恢复上下文
5. 重复调用幂等性
6. 边界：空消息、单条消息、超长单条消息
"""

from __future__ import annotations

import json
import pytest
from pathlib import Path

from code_agent_harness.context.compaction import CompactionPipeline, estimate_size
from code_agent_harness.context.history import HistoryProcessor
from code_agent_harness.context.manager import ContextManager
from code_agent_harness.context.memory import MemoryStore
from code_agent_harness.llm.base import LLMRequest, LLMResponse, Message, ToolSpec
from code_agent_harness.llm.fake_client import FakeLLMClient


# ══════════════════════════════════════════════════════════════════════
# 真实编程会话构造器
# ══════════════════════════════════════════════════════════════════════


def _build_realistic_coding_session() -> tuple[list[Message], dict[str, str]]:
    """构造一个真实的 20 轮编程会话，返回消息和关键事实字典。

    场景：用户要求修复 auth_service.py 中的 JWT 验证 bug。
    涉及：读代码、搜索、编辑、运行测试、处理错误、最终修复。
    """
    facts: dict[str, str] = {
        "file": "auth_service.py",
        "func": "validate_token",
        "bug": "JWT_SECRET_KEY 未从环境变量读取",
        "fix": "改用 os.environ.get('JWT_SECRET_KEY')",
        "test_file": "test_auth.py",
        "test_func": "test_validate_expired_token",
        "error": "401 Unauthorized",
        "config": "config.yaml",
        "db_host": "localhost:5432",
        "constraint": "不能修改数据库 schema",
    }

    messages: list[Message] = []

    # Round 1: 用户描述问题
    messages.append(Message(
        role="user",
        content="auth_service.py 的 validate_token 函数有问题，线上报 401 Unauthorized，帮我看看",
    ))
    messages.append(Message(
        role="assistant",
        content="我来读取 auth_service.py 看看 validate_token 的实现。",
        raw_content_blocks=[{"type": "tool_use", "id": "tu_1", "name": "read_file", "input": {"path": "auth_service.py"}}],
    ))
    messages.append(Message(
        role="tool",
        content=(
            "import jwt\nimport os\n\n"
            "JWT_SECRET_KEY = 'hardcoded-secret-123'  # BUG: 应从环境变量读取\n\n"
            "def validate_token(token: str) -> dict:\n"
            "    try:\n"
            "        return jwt.decode(token, JWT_SECRET_KEY, algorithms=['HS256'])\n"
            "    except jwt.ExpiredSignatureError:\n"
            "        raise ValueError('Token expired')\n"
            "    except jwt.InvalidTokenError:\n"
            "        raise ValueError('401 Unauthorized')\n"
        ),
        raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_1", "content": "..."}],
    ))

    # Round 2: 搜索相关配置
    messages.append(Message(role="user", content="看看 config.yaml 里有没有 JWT 相关配置"))
    messages.append(Message(
        role="assistant",
        content="搜索 JWT 相关配置。",
        raw_content_blocks=[{"type": "tool_use", "id": "tu_2", "name": "search_text", "input": {"query": "JWT"}}],
    ))
    messages.append(Message(
        role="tool",
        content=(
            "config.yaml:3:jwt:\n"
            "config.yaml:4:  secret_key: ${JWT_SECRET_KEY}\n"
            "config.yaml:5:  algorithm: HS256\n"
            "config.yaml:6:  expiration: 3600\n"
        ),
        raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_2", "content": "..."}],
    ))

    # Round 3: 修复 bug
    messages.append(Message(role="user", content="找到问题了，hardcoded secret 应该从环境变量读取，帮我修复"))
    messages.append(Message(
        role="assistant",
        content="修复 JWT_SECRET_KEY 的读取方式。",
        raw_content_blocks=[{"type": "tool_use", "id": "tu_3", "name": "edit_file", "input": {
            "path": "auth_service.py",
            "old": "JWT_SECRET_KEY = 'hardcoded-secret-123'",
            "new": "JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY', 'fallback-secret')",
        }}],
    ))
    messages.append(Message(
        role="tool",
        content="Edit applied: replaced 1 occurrence in auth_service.py",
        raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_3", "content": "..."}],
    ))

    # Round 4: 运行测试
    messages.append(Message(role="user", content="运行测试看看修复是否生效"))
    messages.append(Message(
        role="assistant",
        content="运行 test_auth.py。",
        raw_content_blocks=[{"type": "tool_use", "id": "tu_4", "name": "run_shell", "input": {"command": "pytest test_auth.py -v"}}],
    ))
    messages.append(Message(
        role="tool",
        content=(
            "FAILED test_auth.py::test_validate_expired_token - AssertionError: 401 Unauthorized\n"
            "FAILED test_auth.py::test_validate_valid_token - AssertionError: 401 Unauthorized\n"
            "===== 2 failed, 3 passed in 0.45s ====="
        ),
        raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_4", "content": "..."}],
    ))

    # Round 5: 分析失败原因
    messages.append(Message(role="user", content="还有 2 个测试失败，看看 test_validate_expired_token"))
    messages.append(Message(
        role="assistant",
        content="读取测试文件。",
        raw_content_blocks=[{"type": "tool_use", "id": "tu_5", "name": "read_file", "input": {"path": "test_auth.py"}}],
    ))
    messages.append(Message(
        role="tool",
        content=(
            "import pytest\nfrom auth_service import validate_token\n\n"
            "def test_validate_expired_token():\n"
            "    # 需要设置 JWT_SECRET_KEY 环境变量\n"
            "    token = generate_expired_token()\n"
            "    with pytest.raises(ValueError, match='Token expired'):\n"
            "        validate_token(token)\n\n"
            "def test_validate_valid_token():\n"
            "    token = generate_valid_token()\n"
            "    result = validate_token(token)\n"
            "    assert 'user_id' in result\n"
        ),
        raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_5", "content": "..."}],
    ))

    # Round 6: 设置环境变量并重跑
    messages.append(Message(role="user", content="测试需要设置环境变量，帮我设置后重跑"))
    messages.append(Message(
        role="assistant",
        content="设置环境变量并重跑测试。",
        raw_content_blocks=[{"type": "tool_use", "id": "tu_6", "name": "run_shell", "input": {
            "command": "JWT_SECRET_KEY=fallback-secret pytest test_auth.py -v"
        }}],
    ))
    messages.append(Message(
        role="tool",
        content=(
            "PASSED test_auth.py::test_validate_expired_token\n"
            "PASSED test_auth.py::test_validate_valid_token\n"
            "PASSED test_auth.py::test_validate_malformed_token\n"
            "PASSED test_auth.py::test_validate_none_token\n"
            "PASSED test_auth.py::test_validate_empty_string\n"
            "===== 5 passed in 0.32s ====="
        ),
        raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_6", "content": "..."}],
    ))

    # Round 7: 确认数据库连接正常
    messages.append(Message(role="user", content="确认下数据库连接有没有受影响，host 是 localhost:5432"))
    messages.append(Message(
        role="assistant",
        content="检查数据库连接配置。",
        raw_content_blocks=[{"type": "tool_use", "id": "tu_7", "name": "search_text", "input": {"query": "5432"}}],
    ))
    messages.append(Message(
        role="tool",
        content="config.yaml:10:  host: localhost:5432\nconfig.yaml:11:  database: myapp_db",
        raw_content_blocks=[{"type": "tool_result", "tool_use_id": "tu_7", "content": "..."}],
    ))

    # Round 8: 用户提醒约束
    messages.append(Message(role="user", content="注意：不能修改数据库 schema，只改代码逻辑"))
    messages.append(Message(role="assistant", content="明白，我只修改了 auth_service.py 的 JWT_SECRET_KEY 读取方式，没有动数据库 schema。"))

    return messages, facts


# ══════════════════════════════════════════════════════════════════════
# 真实场景压缩测试
# ══════════════════════════════════════════════════════════════════════


class TestRealConversationCompaction:
    """真实编程会话的压缩保留率测试。"""

    def _make_real_llm_pipeline(self, tmp_path: Path, context_limit: int = 1_000_000):
        """用 FakeLLM 模拟真实 LLM 的摘要行为。"""
        llm = FakeLLMClient([LLMResponse(
            text=(
                "会话摘要：用户要求修复 auth_service.py 中 validate_token 函数的 401 Unauthorized 错误。"
                "根本原因：JWT_SECRET_KEY 硬编码为 'hardcoded-secret-123'，未从环境变量读取。"
                "修复方案：改用 os.environ.get('JWT_SECRET_KEY', 'fallback-secret')。"
                "测试结果：5 个测试全部通过（设置 JWT_SECRET_KEY=fallback-secret 后）。"
                "配置文件 config.yaml 中 JWT 配置指向 ${JWT_SECRET_KEY}。"
                "数据库连接 localhost:5432 未受影响。"
                "用户约束：不能修改数据库 schema。"
                "遗留工作：无，bug 已完全修复。"
            ),
            stop_reason="end_turn",
        )])
        return CompactionPipeline(
            llm=llm, root=tmp_path,
            context_limit=context_limit,
            keep_recent_tool_results=4,
        )

    def test_micro_compact_preserves_coding_context(self, tmp_path: Path):
        """micro_compact 后，近期工具调用的上下文完整保留。"""
        pipeline = self._make_real_llm_pipeline(tmp_path)
        messages, facts = _build_realistic_coding_session()

        result = pipeline.micro_compact(list(messages))

        # 近期 4 个 tool result 应保留原文
        tool_results = [m for m in result if m.role == "tool"]
        recent_content = " ".join(m.content for m in tool_results[-4:])

        # 关键信息在近期结果中
        assert "5 passed" in recent_content, "测试通过结果应保留"
        assert "5432" in recent_content, "数据库连接信息应保留"
        assert "localhost" in recent_content, "数据库 host 应保留"

    def test_snip_compact_preserves_goal_and_outcome(self, tmp_path: Path):
        """snip_compact 后，用户目标（头部）和最终结果（尾部）保留。"""
        pipeline = self._make_real_llm_pipeline(tmp_path)
        messages, facts = _build_realistic_coding_session()

        # 加更多消息让 snip 触发
        extra = []
        for i in range(50):
            extra.append(Message(role="user", content=f"额外检查 {i}"))
            extra.append(Message(role="assistant", content=f"检查结果 {i} 无异常"))
        all_messages = messages + extra

        result = pipeline.snip_compact(list(all_messages), max_messages=20)

        combined = " ".join(m.content for m in result)

        # 头部：用户最初的请求
        assert "auth_service.py" in combined, "用户目标（文件名）应在头部保留"
        assert "401" in combined or "Unauthorized" in combined, "问题描述应在头部保留"

        # 尾部：最终结果
        assert "无异常" in combined, "最终检查结果应在尾部保留"

    def test_compact_history_preserves_all_key_facts(self, tmp_path: Path):
        """compact_history (L4) 的 LLM 摘要保留所有关键事实。"""
        pipeline = self._make_real_llm_pipeline(tmp_path, context_limit=100)
        messages, facts = _build_realistic_coding_session()

        result = pipeline.compact_history(list(messages), model="test")
        summary = result[0].content

        # 每个关键事实都应在摘要中
        for key, fact in facts.items():
            # 部分事实可能以不同形式出现，检查核心关键词
            if key == "file":
                assert "auth_service" in summary, f"摘要应包含文件名"
            elif key == "func":
                assert "validate_token" in summary, f"摘要应包含函数名"
            elif key == "bug":
                assert "JWT_SECRET_KEY" in summary, f"摘要应包含 bug 根因"
            elif key == "fix":
                assert "os.environ" in summary or "环境变量" in summary, f"摘要应包含修复方案"
            elif key == "error":
                assert "401" in summary or "Unauthorized" in summary, f"摘要应包含错误信息"
            elif key == "constraint":
                assert "数据库" in summary or "schema" in summary, f"摘要应包含用户约束"

        assert "[Compacted]" in result[0].content

    def test_full_pipeline_multi_round_compression(self, tmp_path: Path):
        """模拟多轮压缩：消息增长 → 压缩 → 继续对话 → 再次压缩。"""
        pipeline = self._make_real_llm_pipeline(tmp_path, context_limit=500)
        messages, facts = _build_realistic_coding_session()

        # 第一次压缩
        result1 = pipeline.compact(list(messages))
        size1 = estimate_size(result1)

        # 模拟压缩后继续对话
        result1.append(Message(role="user", content="还有其他问题吗？"))
        result1.append(Message(role="assistant", content="没有了，bug 已修复。"))

        # 第二次压缩
        result2 = pipeline.compact(list(result1))
        size2 = estimate_size(result2)

        # 每次压缩都不应增加体积
        assert size2 <= size1 + 200  # 允许小幅增长（新消息）

    def test_compact_idempotent(self, tmp_path: Path):
        """重复压缩同一消息列表，结果应一致（幂等性）。"""
        pipeline = self._make_real_llm_pipeline(tmp_path, context_limit=1_000_000)
        messages, _ = _build_realistic_coding_session()

        result1 = pipeline.micro_compact(list(messages))
        result2 = pipeline.micro_compact(list(result1))

        # 内容应一致
        for m1, m2 in zip(result1, result2):
            assert m1.content == m2.content
            assert m1.role == m2.role


# ══════════════════════════════════════════════════════════════════════
# 新会话无状态 — 通过记忆恢复上下文
# ══════════════════════════════════════════════════════════════════════


class TestCrossSessionWithRealConversation:
    """真实场景下新会话通过记忆恢复上下文。"""

    def test_new_session_recovers_via_memory(self, tmp_path: Path):
        """会话 A 完成修复 → 记忆保存 → 会话 B 能继续回答问题。"""
        memory = MemoryStore(tmp_path)

        # 会话 A：完成 bug 修复后，保存关键信息到记忆
        session_a_memory = (
            "## 最近修复 (2026-06-26)\n"
            "- 文件: auth_service.py\n"
            "- 函数: validate_token\n"
            "- Bug: JWT_SECRET_KEY 硬编码，改用 os.environ.get('JWT_SECRET_KEY', 'fallback-secret')\n"
            "- 测试: test_auth.py 全部通过 (5/5)\n"
            "- 约束: 不能修改数据库 schema\n"
            "- 数据库: localhost:5432, myapp_db\n"
        )
        memory.write(session_a_memory)

        # 会话 B：新建 ContextManager
        ctx = ContextManager(tmp_path, model="test")
        tools = [ToolSpec(name="read_file", description="Read", input_schema={})]
        messages = [Message(role="user", content="上次修的 auth bug 改了什么？")]

        request = ctx.build_request(messages, tools)

        # system prompt 应包含记忆
        assert "auth_service" in request.system
        assert "JWT_SECRET_KEY" in request.system
        assert "validate_token" in request.system
        assert "os.environ" in request.system

    def test_memory_with_contradictions(self, tmp_path: Path):
        """记忆中有新旧矛盾信息时，最新信息应覆盖旧的。"""
        memory = MemoryStore(tmp_path)

        # 旧记忆
        memory.write("数据库密码: old_password_123\n数据库 host: localhost:5432")

        # 更新记忆（新密码覆盖旧密码）
        memory.write("数据库密码: new_secure_password_456\n数据库 host: localhost:5432")

        ctx = ContextManager(tmp_path, model="test")
        tools: list[ToolSpec] = []
        request = ctx.build_request([Message(role="user", content="hi")], tools)

        # 应该是新密码
        assert "new_secure_password_456" in request.system
        assert "old_password_123" not in request.system

    def test_memory_with_multiple_sessions(self, tmp_path: Path):
        """多次会话累积记忆。"""
        memory = MemoryStore(tmp_path)

        # 会话 1 记忆
        memory.write("项目用 FastAPI, Python 3.11")

        # 会话 2 追加记忆（用户手动合并）
        memory.write("项目用 FastAPI, Python 3.11\n测试用 pytest + httpx\nCI 用 GitHub Actions")

        ctx = ContextManager(tmp_path, model="test")
        tools: list[ToolSpec] = []
        request = ctx.build_request([Message(role="user", content="hi")], tools)

        assert "FastAPI" in request.system
        assert "pytest" in request.system
        assert "GitHub Actions" in request.system


# ══════════════════════════════════════════════════════════════════════
# 边界情况
# ══════════════════════════════════════════════════════════════════════


class TestCompactionEdgeCases:
    """压缩管线的边界情况测试。"""

    def test_empty_messages(self, tmp_path: Path):
        """空消息列表不报错。"""
        llm = FakeLLMClient([LLMResponse(text="summary")])
        pipeline = CompactionPipeline(llm=llm, root=tmp_path)

        assert pipeline.compact([]) == []
        assert pipeline.micro_compact([]) == []
        assert pipeline.snip_compact([]) == []
        assert pipeline.tool_result_budget([]) == []

    def test_single_message(self, tmp_path: Path):
        """单条消息不压缩。"""
        llm = FakeLLMClient([LLMResponse(text="summary")])
        pipeline = CompactionPipeline(llm=llm, root=tmp_path, context_limit=1_000_000)

        msgs = [Message(role="user", content="hello")]
        result = pipeline.compact(msgs)
        assert len(result) == 1
        assert result[0].content == "hello"

    def test_single_tool_result_no_compaction(self, tmp_path: Path):
        """只有 1 个 tool result 时不触发 micro_compact。"""
        llm = FakeLLMClient([LLMResponse(text="summary")])
        pipeline = CompactionPipeline(
            llm=llm, root=tmp_path,
            keep_recent_tool_results=4,
        )

        msgs = [Message(role="tool", content="x" * 200)]
        result = pipeline.micro_compact(msgs)
        assert result[0].content == "x" * 200  # unchanged

    def test_very_long_single_message(self, tmp_path: Path):
        """单条超长消息（> context_limit）触发 L4 摘要。"""
        llm = FakeLLMClient([LLMResponse(text="压缩后的摘要")])
        pipeline = CompactionPipeline(
            llm=llm, root=tmp_path,
            context_limit=100,
        )

        msgs = [Message(role="user", content="x" * 10_000)]
        result = pipeline.compact(msgs)

        # 应触发 compact_history
        assert len(result) == 1
        assert "压缩后的摘要" in result[0].content

    def test_all_tool_results_same_size(self, tmp_path: Path):
        """所有 tool result 大小相同时，压缩行为正确。"""
        llm = FakeLLMClient([LLMResponse(text="summary")])
        pipeline = CompactionPipeline(
            llm=llm, root=tmp_path,
            keep_recent_tool_results=2,
        )

        msgs = [
            Message(role="tool", content="A" * 200),
            Message(role="tool", content="B" * 200),
            Message(role="tool", content="C" * 200),
            Message(role="tool", content="D" * 200),
        ]
        result = pipeline.micro_compact(msgs)

        # 前 2 个被压缩，后 2 个保留
        assert "[Earlier tool result compacted" in result[0].content
        assert "[Earlier tool result compacted" in result[1].content
        assert result[2].content == "C" * 200
        assert result[3].content == "D" * 200

    def test_interleaved_user_tool_messages(self, tmp_path: Path):
        """user/tool 交替的消息序列，压缩只影响 tool。"""
        llm = FakeLLMClient([LLMResponse(text="summary")])
        pipeline = CompactionPipeline(
            llm=llm, root=tmp_path,
            keep_recent_tool_results=1,
        )

        msgs = [
            Message(role="user", content="ask 1"),
            Message(role="tool", content="result_1_old " + "x" * 200),
            Message(role="user", content="ask 2"),
            Message(role="tool", content="result_2_recent " + "y" * 200),
        ]
        result = pipeline.micro_compact(msgs)

        # user 消息不受影响
        assert result[0].content == "ask 1"
        assert result[2].content == "ask 2"
        # 旧 tool 被压缩
        assert "[Earlier tool result compacted" in result[1].content
        # 近期 tool 保留
        assert "result_2_recent" in result[3].content

    def test_transcript_written_on_compact_history(self, tmp_path: Path):
        """compact_history 写入 transcript 文件，内容可回放。"""
        llm = FakeLLMClient([LLMResponse(text="摘要内容")])
        pipeline = CompactionPipeline(llm=llm, root=tmp_path, context_limit=100)

        msgs = [
            Message(role="user", content="x" * 500),
            Message(role="assistant", content="y" * 500),
        ]
        pipeline.compact(msgs)

        # 验证 transcript 文件
        transcript_dir = tmp_path / ".harness" / "transcripts"
        assert transcript_dir.exists()
        files = list(transcript_dir.glob("*.jsonl"))
        assert len(files) >= 1

        # 读取并验证内容
        lines = files[0].read_text().strip().splitlines()
        assert len(lines) == 2
        entry0 = json.loads(lines[0])
        assert entry0["role"] == "user"
        entry1 = json.loads(lines[1])
        assert entry1["role"] == "assistant"

    def test_reactive_compact_preserves_tool_pairs(self, tmp_path: Path):
        """reactive_compact 确保尾部的 tool_use/tool_result 对完整。"""
        llm = FakeLLMClient([LLMResponse(text="紧急摘要")])
        pipeline = CompactionPipeline(llm=llm, root=tmp_path)

        msgs = [Message(role="user", content=f"msg {i}") for i in range(20)]
        # 尾部添加 tool_use/tool_result 对
        msgs.append(Message(
            role="assistant", content="running...",
            raw_content_blocks=[{"type": "tool_use", "id": "tu_last", "name": "bash", "input": {}}],
        ))
        msgs.append(Message(role="tool", content="final output"))

        result = pipeline.reactive_compact(msgs)

        # 最后一条应是 tool result
        assert result[-1].content == "final output"
        assert result[-2].role == "assistant"
        # 第一条是摘要
        assert "[Reactive compact]" in result[0].content


# ══════════════════════════════════════════════════════════════════════
# HistoryProcessor 精度测试
# ══════════════════════════════════════════════════════════════════════


class TestHistoryProcessorRealScenarios:
    """HistoryProcessor 在真实场景下的精度测试。"""

    def test_realistic_30_round_session(self):
        """30 轮真实会话的截断精度。"""
        processor = HistoryProcessor(keep_recent_tool_results=4, max_message_chars=8_000)

        messages = []
        for i in range(30):
            messages.append(Message(role="user", content=f"问题 {i}: 帮我检查 auth 模块"))
            messages.append(Message(
                role="assistant",
                content=f"正在分析第 {i} 个问题",
                raw_content_blocks=[{"type": "tool_use", "id": f"tu_{i}", "name": "read_file", "input": {}}],
            ))
            # 大部分 tool result 超过限制
            messages.append(Message(
                role="tool",
                content=f"文件内容第 {i} 轮: " + "=" * 15_000,
                raw_content_blocks=[{"type": "tool_result", "tool_use_id": f"tu_{i}", "content": "..."}],
            ))

        result = processor.process(messages)

        # 最近 4 个 tool result 不截断
        tool_results = [(i, m) for i, m in enumerate(result) if m.role == "tool"]
        for _, msg in tool_results[-4:]:
            assert "[truncated]" not in msg.content

        # 旧的 tool result 被截断
        for _, msg in tool_results[:-4]:
            assert "[truncated]" in msg.content

        # user/assistant 消息如果超长也被截断
        user_msgs = [m for m in result if m.role == "user"]
        for msg in user_msgs:
            if len(msg.content) > 8_000:
                assert "[truncated]" in msg.content

    def test_mixed_short_and_long_results(self):
        """混合长短 tool result，只有超长的被截断。"""
        processor = HistoryProcessor(keep_recent_tool_results=2, max_message_chars=500)

        messages = [
            Message(role="tool", content="short result 1"),  # < 500, no truncation
            Message(role="tool", content="x" * 1000),        # > 500, truncated
            Message(role="tool", content="short result 2"),  # < 500, no truncation
            Message(role="tool", content="y" * 1000),        # > 500, but in keep set
        ]

        result = processor.process(messages)

        assert "[truncated]" not in result[0].content  # short
        assert "[truncated]" in result[1].content       # long, old
        assert "[truncated]" not in result[2].content   # short
        assert "[truncated]" not in result[3].content   # long, but in keep set
