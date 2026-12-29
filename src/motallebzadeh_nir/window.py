"""When live requests are allowed: outside Moscow working hours, weekends and holidays."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

MOSCOW = timezone(timedelta(hours=3))  # no daylight saving time


def allowed(now: float, window: dict[str, Any], margin_minutes: int = 0) -> bool:
    """True if every minute from now to now + margin is outside working hours."""
    first = datetime.fromtimestamp(now, UTC).astimezone(MOSCOW)
    for minute in range(margin_minutes + 1):
        moment = first + timedelta(minutes=minute)
        day_off = moment.weekday() >= 5 or moment.date().isoformat() in window["days_off"]
        if not day_off and window["work_start_hour"] <= moment.hour < window["work_end_hour"]:
            return False
    return True
