from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from code_agent_harness.runtime.execution_scope import ExecutionScope


class TrustLevel(StrEnum):
    TRUSTED = "trusted"
    UNTRUSTED = "untrusted"


@dataclass(frozen=True)
class ContextSection:
    name: str
    priority: int
    trust: TrustLevel
    budget: int
    content: str


class ContextSource(Protocol):
    def collect(self, scope: ExecutionScope) -> ContextSection: ...


def render_sections(sections: list[ContextSection]) -> str:
    rendered: list[str] = []
    for section in sorted(sections, key=lambda item: item.priority):
        if re.fullmatch(r"[A-Za-z0-9_.-]+", section.name) is None:
            raise ValueError("Context section name contains unsafe characters.")
        content = section.content[: section.budget]
        rendered.append(
            f"<{section.trust.value}:{section.name}>\n{content}\n"
            f"</{section.trust.value}:{section.name}>"
        )
    return "\n\n".join(rendered)
