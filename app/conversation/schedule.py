"""Delivery date rules: today to 3 days ahead in India time, never on a Sunday."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")
SUNDAY = 6
# Our assumption, as the brief gives no slot times: do not offer a slot that is already over.
_SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}


def india_now() -> datetime:
    return datetime.now(INDIA)


def available_days(now: datetime) -> list[date]:
    first = 1 if now.hour >= _SLOT_ENDS["evening"] else 0
    days = [now.date() + timedelta(days=offset) for offset in range(first, 4)]
    return [day for day in days if day.weekday() != SUNDAY]


def day_problem(day: date, slot: str | None, now: datetime) -> str | None:
    """Return the template explaining why this day cannot be used, or None if it can."""
    if not now.date() <= day <= now.date() + timedelta(days=3):
        return "bad_day"
    if day.weekday() == SUNDAY:
        return "sunday"
    if day == now.date() and now.hour >= _SLOT_ENDS[slot or "evening"]:
        return "slot_over"
    return None
