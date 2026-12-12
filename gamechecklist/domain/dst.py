"""Daylight-saving change dates, used only for the review-your-times reminder."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

SUNDAY = 6
REMINDER_DAYS_BEFORE = 2
REMINDER_DAYS_AFTER = 5


@dataclass(frozen=True)
class DstChange:
    region: str  # "US" or "EU"
    day: date
    forward: bool  # True: clocks go forward (DST starts)

    @property
    def message(self) -> str:
        way = "go forward" if self.forward else "go back"
        return (
            f"{self.region} clocks {way} on {self.day:%a} {self.day:%b} {self.day.day}. "
            f"Review the reset times of your {self.region} games."
        )


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """n >= 1: nth weekday of the month. n == -1: the last one."""
    if n > 0:
        first = date(year, month, 1)
        offset = (weekday - first.weekday()) % 7
        return first + timedelta(days=offset + 7 * (n - 1))
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def dst_changes(year: int) -> list[DstChange]:
    return sorted(
        [
            DstChange("US", _nth_weekday(year, 3, SUNDAY, 2), True),
            DstChange("US", _nth_weekday(year, 11, SUNDAY, 1), False),
            DstChange("EU", _nth_weekday(year, 3, SUNDAY, -1), True),
            DstChange("EU", _nth_weekday(year, 10, SUNDAY, -1), False),
        ],
        key=lambda c: c.day,
    )


def active_reminders(today: date) -> list[DstChange]:
    """Changes whose reminder window (2 days before .. 5 days after) includes today."""
    out = []
    for change in dst_changes(today.year):
        start = change.day - timedelta(days=REMINDER_DAYS_BEFORE)
        end = change.day + timedelta(days=REMINDER_DAYS_AFTER)
        if start <= today <= end:
            out.append(change)
    return out
