from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path

from code_agent_harness.memory.models import MemoryRecord, MemoryStatus
from code_agent_harness.persistence.json_store import JsonStore
from code_agent_harness.persistence.redaction import Redactor


class MemoryCatalog:
    def __init__(self, root: Path) -> None:
        self.store = JsonStore(root / ".harness" / "memory")
        self.redactor = Redactor()

    def propose(
        self, content: str, source: str, scope: str, confidence: float = 0.5
    ) -> MemoryRecord:
        if self.redactor.redact_text(content) != content:
            raise ValueError("Sensitive content cannot be persisted as memory.")
        record = MemoryRecord.candidate(content[:4000], source, scope, confidence)
        self._save(record)
        return record

    def approve(self, record_id: str) -> MemoryRecord:
        record = self.get(record_id)
        record.status = MemoryStatus.ACTIVE
        record.version += 1
        self._save(record)
        return record

    def reject(self, record_id: str) -> MemoryRecord:
        record = self.get(record_id)
        record.status = MemoryStatus.REJECTED
        record.version += 1
        self._save(record)
        return record

    def get(self, record_id: str) -> MemoryRecord:
        data = self.store.read(record_id)
        data["status"] = MemoryStatus(data["status"])
        return MemoryRecord(**data)

    def select(self, query: str, scope: str, limit: int = 5) -> list[MemoryRecord]:
        terms = {term.lower() for term in query.split() if term}
        now = time.time()
        records: list[tuple[int, MemoryRecord]] = []
        for raw in self.store.list_records():
            raw["status"] = MemoryStatus(raw["status"])
            record = MemoryRecord(**raw)
            if record.status != MemoryStatus.ACTIVE or record.scope != scope:
                continue
            if record.expires_at is not None and record.expires_at <= now:
                continue
            score = sum(term in record.content.lower() for term in terms)
            records.append((score, record))
        records.sort(key=lambda item: (item[0], item[1].confidence), reverse=True)
        return [record for _, record in records[:limit]]

    def _save(self, record: MemoryRecord) -> None:
        data = asdict(record)
        data["status"] = record.status.value
        self.store.write(record.id, data)
