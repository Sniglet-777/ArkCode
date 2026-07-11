from datetime import UTC, datetime
from pathlib import Path

from code_agent_harness.scheduler import FakeClock, Schedule, SchedulerEngine, ScheduleStore


def test_tick_runs_once_with_budget(tmp_path: Path) -> None:
    store = ScheduleStore(tmp_path)
    schedule = Schedule.create("* * * * *", "work", "owner")
    schedule.run_budget = 3
    store.save_schedule(schedule)
    engine = SchedulerEngine(store, FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    calls: list[tuple[str, int]] = []

    first = engine.tick(lambda prompt, budget: calls.append((prompt, budget)) or "ok")
    second = engine.tick(lambda prompt, budget: "duplicate")

    assert first[0].state == "completed"
    assert second == []
    assert calls == [("work", 3)]
