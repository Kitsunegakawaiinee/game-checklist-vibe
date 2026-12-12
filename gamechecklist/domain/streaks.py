"""Missed-streak maths over a per-game history (day -> status). Pure."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from typing import Mapping

from .models import Status

History = Mapping[date, Status]


def current_missed_streak(history: History) -> int:
    """Consecutive missed days ending at the latest day.

    * A pending latest day (today, still open) is ignored.
    * cleared and partial both end the streak.
    * A gap in the calendar ends the streak (we cannot know what happened).
    """
    days = sorted(history, reverse=True)
    if days and history[days[0]] is Status.PENDING:
        days = days[1:]
    count = 0
    prev: date | None = None
    for d in days:
        if prev is not None and d != prev - timedelta(days=1):
            break
        if history[d] is not Status.MISSED:
            break
        count += 1
        prev = d
    return count


def longest_missed_streak(history: History) -> int:
    best = run = 0
    prev: date | None = None
    for d in sorted(history):
        if history[d] is Status.MISSED:
            run = run + 1 if prev is not None and d == prev + timedelta(days=1) else 1
            best = max(best, run)
        else:
            run = 0
        prev = d
    return best


def status_counts(history: History, start: date, end: date) -> Counter:
    """Counts of each status for days in [start, end]."""
    return Counter(s for d, s in history.items() if start <= d <= end)


def misses_in_window(history: History, end: date, days: int) -> int:
    start = end - timedelta(days=days - 1)
    return status_counts(history, start, end)[Status.MISSED]


def last_cleared(history: History) -> date | None:
    cleared = [d for d, s in history.items() if s is Status.CLEARED]
    return max(cleared) if cleared else None
