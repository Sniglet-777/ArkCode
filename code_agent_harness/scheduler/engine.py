from __future__ import annotations

import hashlib
from collections.abc import Callable

from code_agent_harness.scheduler.clock import Clock
from code_agent_harness.scheduler.models import Trigger
from code_agent_harness.scheduler.parser import cron_matches
from code_agent_harness.scheduler.store import ScheduleStore


class SchedulerEngine:
    def __init__(self, store: ScheduleStore, clock: Clock) -> None:
        self.store = store
        self.clock = clock

    def tick(self, runner: Callable[[str, int], str]) -> list[Trigger]:
        now = self.clock.now().replace(second=0, microsecond=0)
        completed: list[Trigger] = []
        for schedule in self.store.list_schedules():
            if not schedule.enabled or not cron_matches(schedule.cron, now):
                continue
            fire_key = f"{schedule.id}:{now.isoformat()}"
            trigger_id = "trigger_" + hashlib.sha256(fire_key.encode()).hexdigest()[:16]
            if self.store.has_trigger(trigger_id):
                continue
            trigger = Trigger(trigger_id, schedule.id, now.isoformat())
            self.store.save_trigger(trigger)
            try:
                trigger.result = runner(schedule.prompt, schedule.run_budget)
                trigger.state = "completed"
            except Exception as exc:
                trigger.result = str(exc)
                trigger.state = "failed"
            self.store.save_trigger(trigger)
            schedule.last_fire_key = fire_key
            self.store.save_schedule(schedule)
            completed.append(trigger)
        return completed
