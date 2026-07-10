from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HookConfig:
    matcher: str
    command: str
    timeout: int = 5

