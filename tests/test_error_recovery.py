"""Error Recovery 单元测试。

验证：
1. RecoveryState 状态管理
2. with_retry 重试逻辑（429/529）
3. prompt-too-long 检测
4. fallback model 切换
5. max_tokens 升级
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from code_agent_harness.runtime.errors import (
    PromptTooLongError,
    RecoveryConfig,
    RecoveryState,
    RuntimeLimitError,
    is_overloaded_error,
    is_prompt_too_long_error,
    is_rate_limit_error,
    retry_delay,
    with_retry,
)


# ── 错误检测 ──


class TestErrorDetection:
    def test_rate_limit_by_name(self):
        exc = type("RateLimitError", (Exception,), {})("rate limited")
        assert is_rate_limit_error(exc) is True

    def test_rate_limit_by_code(self):
        exc = Exception("429 Too Many Requests")
        assert is_rate_limit_error(exc) is True

    def test_overloaded_by_name(self):
        exc = type("OverloadedError", (Exception,), {})("server busy")
        assert is_overloaded_error(exc) is True

    def test_overloaded_by_code(self):
        exc = Exception("529 overloaded")
        assert is_overloaded_error(exc) is True

    def test_prompt_too_long_by_keywords(self):
        exc = Exception("prompt is too long for the model")
        assert is_prompt_too_long_error(exc) is True

    def test_prompt_too_long_by_context_length(self):
        exc = Exception("context_length_exceeded: max 200000 tokens")
        assert is_prompt_too_long_error(exc) is True

    def test_prompt_too_long_by_max_context(self):
        exc = Exception("max_context_window reached")
        assert is_prompt_too_long_error(exc) is True

    def test_not_prompt_too_long(self):
        exc = Exception("some other error")
        assert is_prompt_too_long_error(exc) is False

    def test_not_rate_limit(self):
        exc = Exception("connection timeout")
        assert is_rate_limit_error(exc) is False

    def test_not_overloaded(self):
        exc = Exception("invalid api key")
        assert is_overloaded_error(exc) is False


# ── retry_delay ──


class TestRetryDelay:
    def test_first_attempt(self):
        delay = retry_delay(0, 500)
        assert 0.5 <= delay <= 0.625  # 500ms + 0-25% jitter

    def test_exponential_backoff(self):
        d0 = retry_delay(0, 500)
        d1 = retry_delay(1, 500)
        d2 = retry_delay(2, 500)
        # 基础延迟翻倍：500 → 1000 → 2000
        assert d1 > d0
        assert d2 > d1

    def test_max_cap(self):
        delay = retry_delay(10, 500)
        # 不超过 32s + 25% jitter = 40s
        assert delay <= 40.0


# ── RecoveryState ──


class TestRecoveryState:
    def test_initial_state(self):
        state = RecoveryState()
        assert state.has_escalated is False
        assert state.recovery_count == 0
        assert state.consecutive_529 == 0
        assert state.has_attempted_reactive_compact is False

    def test_escalate_max_tokens(self):
        state = RecoveryState(config=RecoveryConfig(escalated_max_tokens=16_000))
        result = state.escalate_max_tokens()
        assert result == 16_000
        assert state.has_escalated is True

    def test_record_529_below_threshold(self):
        config = RecoveryConfig(max_consecutive_529=2, fallback_model="fallback")
        state = RecoveryState(config=config)
        result = state.record_529()
        assert result is None  # 还没到阈值
        assert state.consecutive_529 == 1

    def test_record_529_triggers_fallback(self):
        config = RecoveryConfig(max_consecutive_529=2, fallback_model="fallback-model")
        state = RecoveryState(config=config)
        state.consecutive_529 = 1  # 已有 1 次
        result = state.record_529()
        assert result == "fallback-model"
        assert state.current_model == "fallback-model"
        assert state.consecutive_529 == 0  # 重置

    def test_record_529_no_fallback(self):
        config = RecoveryConfig(max_consecutive_529=2, fallback_model="")
        state = RecoveryState(config=config, current_model="main")
        state.consecutive_529 = 1
        result = state.record_529()
        assert result is None
        assert state.current_model == "main"  # 不切换

    def test_reset_after_success(self):
        state = RecoveryState()
        state.consecutive_529 = 2
        state.has_escalated = True
        state.reset_after_success()
        assert state.consecutive_529 == 0
        assert state.has_escalated is False

    def test_record_recovery_within_limit(self):
        config = RecoveryConfig(max_retries=3)
        state = RecoveryState(config=config)
        assert state.record_recovery() is True
        assert state.record_recovery() is True
        assert state.record_recovery() is True
        assert state.recovery_count == 3

    def test_record_recovery_exceeds_limit(self):
        config = RecoveryConfig(max_retries=2)
        state = RecoveryState(config=config)
        assert state.record_recovery() is True
        assert state.record_recovery() is True
        assert state.record_recovery() is False  # 第 3 次超限


# ── with_retry ──


class TestWithRetry:
    def test_success_first_try(self):
        state = RecoveryState()
        result = with_retry(lambda: "ok", state)
        assert result == "ok"

    def test_success_after_rate_limit(self):
        state = RecoveryState(config=RecoveryConfig(base_delay_ms=1))
        call_count = 0

        def fn():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise Exception("429 rate limit")
            return "ok"

        result = with_retry(fn, state)
        assert result == "ok"
        assert call_count == 2

    def test_success_after_overloaded(self):
        state = RecoveryState(config=RecoveryConfig(base_delay_ms=1))
        call_count = 0

        def fn():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise Exception("529 overloaded")
            return "ok"

        result = with_retry(fn, state)
        assert result == "ok"

    def test_max_retries_exceeded(self):
        config = RecoveryConfig(max_retries=2, base_delay_ms=1)
        state = RecoveryState(config=config)

        with pytest.raises(RuntimeLimitError, match="Max retries"):
            with_retry(lambda: (_ for _ in ()).throw(Exception("429 rate limit")), state)

    def test_non_retryable_error_propagates(self):
        state = RecoveryState(config=RecoveryConfig(base_delay_ms=1))
        with pytest.raises(ValueError, match="bad input"):
            with_retry(lambda: (_ for _ in ()).throw(ValueError("bad input")), state)

    def test_on_retry_callback(self):
        config = RecoveryConfig(max_retries=2, base_delay_ms=1)
        state = RecoveryState(config=config)
        retries = []

        def fn():
            if not retries:
                raise Exception("429 rate limit")
            return "ok"

        with_retry(fn, state, on_retry=lambda a, d, t: retries.append((a, t)))
        assert len(retries) == 1
        assert retries[0][1] == "429"
