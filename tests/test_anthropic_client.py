"""AnthropicClient 单元测试。

验证：
1. 消息格式转换（harness Message → Anthropic API format）
2. 响应解析（Anthropic response → LLMResponse）
3. tool_use/tool_result 往返正确性
4. raw_content_blocks 保留
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from code_agent_harness.llm.anthropic_client import (
    AnthropicClient,
    _convert_tools,
    _is_tool_result_blocks,
    _messages_to_anthropic,
    _parse_response,
)
from code_agent_harness.llm.base import LLMRequest, Message, ToolCall, ToolSpec


# ── _convert_tools ──


class TestConvertTools:
    def test_empty(self):
        assert _convert_tools([]) == []

    def test_single_tool(self):
        specs = [ToolSpec(name="bash", description="Run shell", input_schema={"type": "object"})]
        result = _convert_tools(specs)
        assert len(result) == 1
        assert result[0]["name"] == "bash"
        assert result[0]["description"] == "Run shell"
        assert result[0]["input_schema"] == {"type": "object"}


# ── _is_tool_result_blocks ──


class TestIsToolResultBlocks:
    def test_empty(self):
        assert _is_tool_result_blocks([]) is False

    def test_tool_result(self):
        blocks = [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]
        assert _is_tool_result_blocks(blocks) is True

    def test_text_block(self):
        blocks = [{"type": "text", "text": "hello"}]
        assert _is_tool_result_blocks(blocks) is False

    def test_tool_use_block(self):
        blocks = [{"type": "tool_use", "id": "t1", "name": "bash", "input": {}}]
        assert _is_tool_result_blocks(blocks) is False


# ── _messages_to_anthropic ──


class TestMessagesToAnthropic:
    def test_user_message(self):
        msgs = [Message(role="user", content="hello")]
        result = _messages_to_anthropic(msgs)
        assert result == [{"role": "user", "content": "hello"}]

    def test_assistant_message(self):
        msgs = [Message(role="assistant", content="hi")]
        result = _messages_to_anthropic(msgs)
        assert result == [{"role": "assistant", "content": "hi"}]

    def test_tool_message_without_raw_blocks(self):
        msgs = [Message(role="tool", content="output")]
        result = _messages_to_anthropic(msgs)
        assert result == [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "unknown", "content": "output"}]}]

    def test_assistant_with_tool_use_raw_blocks(self):
        blocks = [
            {"type": "text", "text": "Let me run that."},
            {"type": "tool_use", "id": "tu_1", "name": "bash", "input": {"command": "ls"}},
        ]
        msgs = [Message(role="assistant", content="Let me run that.", raw_content_blocks=blocks)]
        result = _messages_to_anthropic(msgs)
        assert result[0]["role"] == "assistant"
        assert result[0]["content"] is blocks

    def test_tool_with_raw_blocks_gets_user_role(self):
        blocks = [{"type": "tool_result", "tool_use_id": "tu_1", "content": "file.txt"}]
        msgs = [Message(role="tool", content="bash: file.txt", raw_content_blocks=blocks)]
        result = _messages_to_anthropic(msgs)
        # tool_result 必须使用 role="user"
        assert result[0]["role"] == "user"
        assert result[0]["content"] is blocks

    def test_multi_turn_round_trip(self):
        """模拟完整的 assistant(tool_use) → tool(tool_result) 往返。"""
        msgs = [
            Message(role="user", content="list files"),
            Message(
                role="assistant", content="Let me check.",
                raw_content_blocks=[
                    {"type": "text", "text": "Let me check."},
                    {"type": "tool_use", "id": "tu_1", "name": "bash", "input": {"command": "ls"}},
                ],
            ),
            Message(
                role="tool", content="bash: file.txt",
                raw_content_blocks=[
                    {"type": "tool_result", "tool_use_id": "tu_1", "content": "file.txt"},
                ],
            ),
        ]
        result = _messages_to_anthropic(msgs)
        assert len(result) == 3
        assert result[0]["role"] == "user"
        assert result[1]["role"] == "assistant"
        assert result[2]["role"] == "user"  # tool_result 必须是 user role
        assert result[2]["content"][0]["type"] == "tool_result"
        assert result[2]["content"][0]["tool_use_id"] == "tu_1"


# ── _parse_response ──


class TestParseResponse:
    def _make_mock_response(self, content_blocks, stop_reason="end_turn"):
        response = MagicMock()
        response.id = "msg_123"
        response.model = "claude-sonnet-4-6"
        response.stop_reason = stop_reason
        response.content = []
        for block in content_blocks:
            b = MagicMock()
            b.type = block["type"]
            if block["type"] == "text":
                b.text = block["text"]
            elif block["type"] == "tool_use":
                b.id = block["id"]
                b.name = block["name"]
                b.input = block["input"]
            response.content.append(b)
        return response

    def test_text_only(self):
        resp = self._make_mock_response([{"type": "text", "text": "hello"}])
        result = _parse_response(resp)
        assert result.text == "hello"
        assert result.tool_calls == []
        assert result.stop_reason == "end_turn"
        assert len(result.raw_content_blocks) == 1
        assert result.raw_content_blocks[0]["type"] == "text"

    def test_tool_use_only(self):
        resp = self._make_mock_response(
            [{"type": "tool_use", "id": "tu_1", "name": "bash", "input": {"command": "ls"}}],
            stop_reason="tool_use",
        )
        result = _parse_response(resp)
        assert result.text == ""
        assert len(result.tool_calls) == 1
        assert result.tool_calls[0].id == "tu_1"
        assert result.tool_calls[0].name == "bash"
        assert result.stop_reason == "tool_use"

    def test_mixed_text_and_tool_use(self):
        resp = self._make_mock_response([
            {"type": "text", "text": "I'll check."},
            {"type": "tool_use", "id": "tu_1", "name": "bash", "input": {"command": "ls"}},
        ], stop_reason="tool_use")
        result = _parse_response(resp)
        assert result.text == "I'll check."
        assert len(result.tool_calls) == 1
        assert len(result.raw_content_blocks) == 2

    def test_multiple_tool_uses(self):
        resp = self._make_mock_response([
            {"type": "tool_use", "id": "tu_1", "name": "bash", "input": {"command": "ls"}},
            {"type": "tool_use", "id": "tu_2", "name": "read_file", "input": {"path": "a.py"}},
        ], stop_reason="tool_use")
        result = _parse_response(resp)
        assert len(result.tool_calls) == 2
        assert result.tool_calls[0].name == "bash"
        assert result.tool_calls[1].name == "read_file"


# ── AnthropicClient 初始化 ──


class TestAnthropicClientInit:
    @patch("code_agent_harness.llm.anthropic_client._load_dotenv_if_available")
    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key", "ANTHROPIC_BASE_URL": "", "ANTHROPIC_AUTH_TOKEN": ""}, clear=False)
    def test_init_with_env_key(self, _mock_dotenv):
        mock_anthropic_cls = MagicMock()
        with patch.dict("sys.modules", {"anthropic": MagicMock(Anthropic=mock_anthropic_cls)}):
            AnthropicClient()
            # 未显式传入 api_key 时，SDK 从环境变量读取；base_url 为空时不传
            mock_anthropic_cls.assert_called_once_with()

    @patch("code_agent_harness.llm.anthropic_client._load_dotenv_if_available")
    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key", "ANTHROPIC_BASE_URL": "https://custom.api.com", "ANTHROPIC_AUTH_TOKEN": ""}, clear=False)
    def test_init_with_base_url(self, _mock_dotenv):
        mock_anthropic_cls = MagicMock()
        with patch.dict("sys.modules", {"anthropic": MagicMock(Anthropic=mock_anthropic_cls)}):
            AnthropicClient()
            mock_anthropic_cls.assert_called_once_with(base_url="https://custom.api.com")

    @patch("code_agent_harness.llm.anthropic_client._load_dotenv_if_available")
    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "", "ANTHROPIC_BASE_URL": "", "ANTHROPIC_AUTH_TOKEN": ""}, clear=False)
    def test_init_with_explicit_key(self, _mock_dotenv):
        mock_anthropic_cls = MagicMock()
        with patch.dict("sys.modules", {"anthropic": MagicMock(Anthropic=mock_anthropic_cls)}):
            AnthropicClient(api_key="explicit-key")
            mock_anthropic_cls.assert_called_once_with(api_key="explicit-key")
