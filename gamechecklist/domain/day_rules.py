"""Pure day rules: which sheet day is it, and when is each game's deadline.

The sheet day is a 24h window that starts at ``cutoff`` (default 07:00 Thai
time). Everything here takes aware datetimes in the same timezone and returns
the same, so Thai time never needs converting.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, tzinfo

from .models import DisplayState, Status

DEFAULT_CUTOFF = time(7, 0)


def _shift(cutoff: time) -> timedelta:
    return timedelta(hours=cutoff.hour, minutes=cutoff.minute)


def sheet_day(now: datetime, cutoff: time = DEFAULT_CUTOFF) -> date:
    """(now - cutoff).date(): 03:00 on Apr 2 is still Apr 1, 07:00 is Apr 2."""
    return (now - _shift(cutoff)).date()


def window_start(day: date, cutoff: time = DEFAULT_CUTOFF, tz: tzinfo | None = None) -> datetime:
    return datetime.combine(day, cutoff, tzinfo=tz)


def window_end(day: date, cutoff: time = DEFAULT_CUTOFF, tz: tzinfo | None = None) -> datetime:
    return window_start(day + timedelta(days=1), cutoff, tz)


def deadline(
    reset: time,
    day: date,
    cutoff: time = DEFAULT_CUTOFF,
    tz: tzinfo | None = None,
) -> datetime:
    """First occurrence of ``reset`` inside the window (start, start + 24h].

    A reset equal to the cutoff lands at the *end* of the window.
    """
    start = window_start(day, cutoff, tz)
    candidate = datetime.combine(day, reset, tzinfo=tz)
    if candidate <= start:
        candidate = datetime.combine(day + timedelta(days=1), reset, tzinfo=tz)
    return candidate


def display_state(
    status: Status | None,
    dl: datetime,
    now: datetime,
    due_soon_hours: int = 2,
) -> DisplayState:
    if status is None:
        return DisplayState.UNTRACKED
    if status is Status.CLEARED:
        return DisplayState.CLEARED
    if status is Status.PARTIAL:
        return DisplayState.PARTIAL
    if status is Status.MISSED:
        return DisplayState.MISSED
    if now >= dl:
        return DisplayState.OVERDUE
    if dl - now <= timedelta(hours=due_soon_hours):
        return DisplayState.DUE_SOON
    return DisplayState.PENDING


def format_timedelta(td: timedelta) -> str:
    total = abs(int(td.total_seconds()))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"{days}d {hours}h" if hours else f"{days}d"
    if hours and minutes:
        return f"{hours}h {minutes}m"
    if hours:
        return f"{hours}h"
    if minutes:
        return f"{minutes}m"
    return "<1m"
