"""Injectable clock. Services never call datetime.now() directly."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo


def resolve_tz(name: str) -> tzinfo:
    """Resolve a timezone name; Asia/Bangkok falls back to a fixed +07:00
    (Thailand has no DST) when the tz database is missing, e.g. on Windows
    without the ``tzdata`` package."""
    try:
        return ZoneInfo(name)
    except Exception:
        if name == "Asia/Bangkok":
            return timezone(timedelta(hours=7), "ICT")
        raise ValueError(f"Unknown timezone {name!r}. Try: pip install tzdata")


class Clock(ABC):
    tz: tzinfo

    @abstractmethod
    def now(self) -> datetime:
        """Aware datetime in the base timezone."""


class SystemClock(Clock):
    def __init__(self, tz: tzinfo):
        self.tz = tz

    def now(self) -> datetime:
        return datetime.now(self.tz)


class FakeClock(Clock):
    """Settable clock for tests."""

    def __init__(self, start: datetime):
        if start.tzinfo is None:
            raise ValueError("FakeClock needs an aware datetime")
        self.tz = start.tzinfo
        self._now = start

    def now(self) -> datetime:
        return self._now

    def set(self, value: datetime) -> None:
        self._now = value

    def advance(self, **kwargs) -> None:
        self._now += timedelta(**kwargs)
