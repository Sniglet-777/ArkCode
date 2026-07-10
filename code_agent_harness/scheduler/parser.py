from __future__ import annotations

from datetime import datetime

_LIMITS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))


def _matches(field: str, value: int, low: int, high: int) -> bool:
    for part in field.split(","):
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
        if start <= value <= end and (value - start) % step == 0:
            return True
    return False


def cron_matches(expression: str, moment: datetime) -> bool:
    fields = expression.split()
    if len(fields) != 5:
        raise ValueError("cron expression must have five fields")
    # datetime: Monday=0; cron: Sunday=0 or 7, Monday=1.
    cron_weekday = (moment.weekday() + 1) % 7
    values = (moment.minute, moment.hour, moment.day, moment.month, cron_weekday)
    fields[-1] = ",".join(
        "0" if item.strip() == "7" else item for item in fields[-1].split(",")
    )
    return all(
        _matches(field, value, low, high)
        for field, value, (low, high) in zip(fields, values, _LIMITS, strict=True)
    )
