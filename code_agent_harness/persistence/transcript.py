from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from code_agent_harness.persistence.redaction import Redactor


@dataclass(frozen=True)
class TranscriptEvent:
    session_id: str
    type: str
    payload: dict[str, Any]
    ts: float


class TranscriptStore:
    def __init__(self, root: Path, session_id: str) -> None:
        self.root = root
        self.session_id = session_id
        self.path = root / ".harness" / "sessions" / f"{session_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.redactor = Redactor()

    def append(self, event_type: str, payload: dict[str, Any]) -> TranscriptEvent:
        event = TranscriptEvent(
            session_id=self.session_id,
            type=event_type,
            payload=self.redactor.redact(payload),
            ts=time.time(),
        )
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(event), ensure_ascii=False) + "\n")
        return event

    def read_events(self) -> list[TranscriptEvent]:
        events: list[TranscriptEvent] = []
        if not self.path.exists():
            return events
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(TranscriptEvent(**json.loads(line)))
        return events
