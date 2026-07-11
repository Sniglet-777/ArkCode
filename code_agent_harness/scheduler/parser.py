from __future__ import annotations

from datetime import datetime

_LIMITS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))


def _expand(field: str, low: int, high: int, *, weekday: bool = False) -> set[int]:
    values: set[int] = set()
    for part in field.split(","):
        if not part:
            raise ValueError("cron field contains an empty item")
        step = 1
        if "/" in part:
            part, raw_step = part.split("/", 1)
            step = int(raw_step)
            if step <= 0:
                raise ValueError("cron step must be positive")
        if part == "*":
            start, end = low, high
        elif "-" in part:
            start, end = (int(item) for item in part.split("-", 1))
        else:
            start = end = int(part)
        if start < low or end > high or start > end:
            raise ValueError("cron field outside allowed range")
        values.update(range(start, end + 1, step))
    if weekday:
        return {0 if value == 7 else value for value in values}
    return values


def cron_matches(expression: str, moment: datetime) -> bool:
    fields = expression.split()
    if len(fields) != 5:
        raise ValueError("cron expression must have five fields")
    # datetime: Monday=0; cron: Sunday=0 or 7, Monday=1.
    cron_weekday = (moment.weekday() + 1) % 7
    minute = _expand(fields[0], *_LIMITS[0])
    hour = _expand(fields[1], *_LIMITS[1])
    day = _expand(fields[2], *_LIMITS[2])
    month = _expand(fields[3], *_LIMITS[3])
    weekday = _expand(fields[4], *_LIMITS[4], weekday=True)
    basic = moment.minute in minute and moment.hour in hour and moment.month in month
    day_matches = moment.day in day
    weekday_matches = cron_weekday in weekday
    day_wildcard = day == set(range(1, 32))
    weekday_wildcard = weekday == set(range(0, 7))
    if not day_wildcard and not weekday_wildcard:
        calendar_match = day_matches or weekday_matches
    else:
        calendar_match = day_matches and weekday_matches
    return basic and calendar_match
