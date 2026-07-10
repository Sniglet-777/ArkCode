from datetime import UTC, datetime

import pytest

from code_agent_harness.scheduler.parser import cron_matches


def test_cron_wildcard_range_and_step() -> None:
    moment = datetime(2026, 7, 10, 12, 30, tzinfo=UTC)
    assert cron_matches("*/15 9-17 * * *", moment)
    assert not cron_matches("*/20 9-17 * * *", moment)


def test_invalid_cron_fails() -> None:
    with pytest.raises(ValueError):
        cron_matches("61 * * * *", datetime.now(UTC))
