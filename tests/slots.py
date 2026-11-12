"""A meeting time that fits the working week, for tests that need one."""

from datetime import UTC, datetime, timedelta


def workday(days: int, hour: int = 10) -> datetime:
    """Return `hour`:00 UTC, `days` days from today, moved to a weekday.

    A Saturday or Sunday moves on to the Monday after, since weekends are
    days off by default. The tests run in UTC.
    """
    day = datetime.now(UTC).replace(
        hour=hour, minute=0, second=0, microsecond=0
    ) + timedelta(days=days)
    while day.isoweekday() > 5:
        day += timedelta(days=1)
    return day
