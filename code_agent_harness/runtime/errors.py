"""错误恢复系统：重试、降级、模型切换。

对应 s20_comprehensive/code.py 中的：
- RecoveryState 类
- with_retry() 函数
- is_prompt_too_long_error() 函数
- MAX_RETRIES / MAX_CONSECUTIVE_529 / BASE_DELAY_MS 常量
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

T = TypeVar("T")

# ── 默认常量（可通过 RecoveryConfig 覆盖） ──

DEFAULT_MAX_RETRIES = 5
DEFAULT_MAX_CONSECUTIVE_529 = 3
DEFAULT_BASE_DELAY_MS = 1000
DEFAULT_ESCALATED_MAX_TOKENS = 16_000


@dataclass
class RecoveryConfig:
    """恢复策略配置。"""
    max_retries: int = DEFAULT_MAX_RETRIES
    max_consecutive_529: int = DEFAULT_MAX_CONSECUTIVE_529
    base_delay_ms: int = DEFAULT_BASE_DELAY_MS
    escalated_max_tokens: int = DEFAULT_ESCALATED_MAX_TOKENS
    fallback_model: str = ""


class RuntimeLimitError(RuntimeError):
    """当所有重试耗尽后抛出。"""
    pass


class PromptTooLongError(RuntimeError):
    """当 prompt 超出上下文窗口时抛出。"""
    pass


@dataclass
class RecoveryState:
    """跟踪错误恢复状态，在多个 LLM 调用之间持久化。

    字段：
    - has_escalated: 是否已升级 max_tokens
    - recovery_count: 连续恢复（continuation）次数
    - consecutive_529: 连续 529 overloaded 错误次数
    - has_attempted_reactive_compact: 是否已尝试 reactive compaction
    - current_model: 当前使用的模型（可能因 529 降级切换到 fallback）
    """
    config: RecoveryConfig = field(default_factory=RecoveryConfig)
    has_escalated: bool = False
    recovery_count: int = 0
    consecutive_529: int = 0
    has_attempted_reactive_compact: bool = False
    current_model: str = ""

    def __post_init__(self) -> None:
        if not self.current_model:
            self.current_model = ""  # 由调用者设置

    def reset_after_success(self) -> None:
        """成功调用后重置瞬态计数器。"""
        self.consecutive_529 = 0
        self.has_escalated = False

    def escalate_max_tokens(self) -> int:
        """升级 max_tokens，返回升级后的值。"""
        self.has_escalated = True
        return self.config.escalated_max_tokens

    def record_529(self) -> str | None:
        """记录一次 529 错误。如果超过阈值，切换到 fallback model。"""
        self.consecutive_529 += 1
        if (self.consecutive_529 >= self.config.max_consecutive_529
                and self.config.fallback_model):
            self.current_model = self.config.fallback_model
            self.consecutive_529 = 0
            return self.current_model
        return None

    def record_recovery(self) -> bool:
        """记录一次 recovery 尝试。返回是否还可以继续。"""
        self.recovery_count += 1
        return self.recovery_count <= self.config.max_retries


def retry_delay(attempt: int, base_delay_ms: int) -> float:
    """指数退避 + 随机抖动。"""
    base: float = float(min(base_delay_ms * (2**attempt), 32_000)) / 1000
    jitter = float(random.random()) * base * 0.25
    return float(base + jitter)


def is_rate_limit_error(exc: Exception) -> bool:
    """检测 429 Rate Limit 错误。"""
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    return "ratelimit" in name or "429" in msg


def is_overloaded_error(exc: Exception) -> bool:
    """检测 529 Overloaded 错误。"""
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    return "overloaded" in name or "529" in msg or "overloaded" in msg


def is_prompt_too_long_error(exc: Exception) -> bool:
    """检测 prompt-too-long / context_length_exceeded 错误。"""
    msg = str(exc).lower()
    return (
        ("prompt" in msg and "long" in msg)
        or "context_length_exceeded" in msg
        or "max_context_window" in msg
    )


def with_retry(
    fn: Callable[[], T],
    state: RecoveryState,
    on_retry: Callable[[int, float, str], None] | None = None,
) -> T:
    """带重试的 LLM 调用包装器。

    处理：
    - 429 Rate Limit: 指数退避重试
    - 529 Overloaded: 指数退避重试 + 连续错误时切换 fallback model
    - 其他异常: 直接抛出

    Args:
        fn: 要执行的函数（通常是 LLM 调用）
        state: 恢复状态（在多次调用间共享）
        on_retry: 可选回调 (attempt, delay, error_type) -> None，用于日志

    Returns:
        fn() 的返回值

    Raises:
        RuntimeLimitError: 当重试次数耗尽
        其他 Exception: 非 429/529 类型的异常直接抛出
    """
    config = state.config
    for attempt in range(config.max_retries):
        try:
            result = fn()
            state.consecutive_529 = 0
            return result
        except Exception as exc:
            if is_rate_limit_error(exc):
                delay = retry_delay(attempt, config.base_delay_ms)
                if on_retry:
                    on_retry(attempt, delay, "429")
                time.sleep(delay)
                continue
            if is_overloaded_error(exc):
                switched = state.record_529()
                delay = retry_delay(attempt, config.base_delay_ms)
                if on_retry:
                    on_retry(attempt, delay, f"529{f' → {switched}' if switched else ''}")
                time.sleep(delay)
                continue
            raise
    raise RuntimeLimitError(f"Max retries ({config.max_retries}) exceeded")
