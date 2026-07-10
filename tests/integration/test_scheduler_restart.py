from datetime import UTC, datetime
from pathlib import Path

from code_agent_harness.scheduler import FakeClock, Schedule, SchedulerEngine, ScheduleStore


def test_restart_does_not_repeat_fire(tmp_path: Path) -> None:
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=UTC))
    store = ScheduleStore(tmp_path)
    store.save_schedule(Schedule.create("* * * * *", "work", "owner"))
    assert len(SchedulerEngine(store, clock).tick(lambda prompt, budget: "ok")) == 1
    assert SchedulerEngine(ScheduleStore(tmp_path), clock).tick(lambda prompt, budget: "bad") == []
