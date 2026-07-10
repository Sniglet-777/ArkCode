from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from code_agent_harness.llm.base import Message


@dataclass
class AgentSession:
    id: str = field(default_factory=lambda: f"sess_{uuid.uuid4().hex[:8]}")
    messages: list[Message] = field(default_factory=list)
