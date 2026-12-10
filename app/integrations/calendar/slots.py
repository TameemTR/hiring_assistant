"""Finding a free interview time. Pure functions: no database, no network."""

from datetime import datetime, timedelta, timezone

DHAKA = timezone(timedelta(hours=6))  # Bangladesh has no daylight saving
WEEKEND = (4, 5)  # Friday and Saturday (Monday is 0)
DAY_START_HOUR = 10
DAY_END_HOUR = 17


def find_free_slot(
    earliest: datetime,
    busy: list[tuple[datetime, datetime]],
    minutes: int,
    *,
    search_days: int = 30,
) -> tuple[datetime, datetime] | None:
    """The first slot of this length at or after `earliest`, inside working hours (10:00-17:00 Bangladesh time,
    Sunday to Thursday), that overlaps nothing in `busy`. None if there is no such slot in `search_days` days."""
    length = timedelta(minutes=minutes)
    first_day = earliest.astimezone(DHAKA).replace(hour=0, minute=0, second=0, microsecond=0)
    for offset in range(search_days + 1):
        day = first_day + timedelta(days=offset)
        if day.weekday() in WEEKEND:
            continue
        start = day.replace(hour=DAY_START_HOUR)
        day_end = day.replace(hour=DAY_END_HOUR)
        while start + length <= day_end:
            end = start + length
            if start >= earliest and not any(start < b_end and b_start < end for b_start, b_end in busy):
                return start, end
            start += length
    return None
