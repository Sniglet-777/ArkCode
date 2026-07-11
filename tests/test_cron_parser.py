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


def test_weekday_alias_lists_ranges_and_steps() -> None:
    sunday = datetime(2026, 7, 5, 0, 0, tzinfo=UTC)
    assert cron_matches("0 0 * * 7", sunday)
    assert cron_matches("0 0 * * 5-7", sunday)
    assert cron_matches("0 0 * * 1,3,7", sunday)
    assert cron_matches("0 0 * * 7/2", sunday)


def test_restricted_dom_and_dow_use_standard_or_semantics() -> None:
    sunday_not_first = datetime(2026, 7, 5, 0, 0, tzinfo=UTC)
    first_not_sunday = datetime(2026, 7, 1, 0, 0, tzinfo=UTC)
    neither = datetime(2026, 7, 2, 0, 0, tzinfo=UTC)
    assert cron_matches("0 0 1 * 0", sunday_not_first)
    assert cron_matches("0 0 1 * 0", first_not_sunday)
    assert not cron_matches("0 0 1 * 0", neither)


@pytest.mark.parametrize("expression", ["0 0 * * 8", "0 0 * * 7-5", "0 0 * * 1,,2"])
def test_invalid_weekday_expressions_fail(expression: str) -> None:
    with pytest.raises(ValueError):
        cron_matches(expression, datetime.now(UTC))
