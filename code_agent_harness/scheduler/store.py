from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from code_agent_harness.persistence.json_store import JsonStore
from code_agent_harness.scheduler.models import Schedule, Trigger


class ScheduleStore:
    def __init__(self, root: Path) -> None:
        self.schedules = JsonStore(root / ".harness" / "schedules")
        self.triggers = JsonStore(root / ".harness" / "triggers")

    def save_schedule(self, schedule: Schedule) -> None:
        self.schedules.write(schedule.id, asdict(schedule))

    def list_schedules(self) -> list[Schedule]:
        return [Schedule(**item) for item in self.schedules.list_records()]

    def save_trigger(self, trigger: Trigger) -> None:
        self.triggers.write(trigger.id, asdict(trigger))

    def has_trigger(self, trigger_id: str) -> bool:
        return self.triggers.path_for(trigger_id).exists()
