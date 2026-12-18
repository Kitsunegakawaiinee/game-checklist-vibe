"""Plain domain objects. No I/O, no framework imports."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from enum import Enum


class Status(str, Enum):
    PENDING = "pending"
    CLEARED = "cleared"
    PARTIAL = "partial"
    MISSED = "missed"

    @property
    def label(self) -> str:
        return self.value.capitalize()


class Source(str, Enum):
    USER = "user"
    AUTO = "auto"


class DisplayState(str, Enum):
    """Computed, never stored. Drives colours and the Focus list."""

    CLEARED = "cleared"
    PARTIAL = "partial"
    MISSED = "missed"
    OVERDUE = "overdue"
    DUE_SOON = "due_soon"
    PENDING = "pending"
    UNTRACKED = "untracked"  # no record for the day (game added after its deadline)


# Games shown on the Focus page. Partial is left out on purpose: it means "done for now".
FOCUS_STATUSES = frozenset({Status.PENDING})
# Statuses that end a run of missed days.
STREAK_BREAKING = frozenset({Status.CLEARED, Status.PARTIAL})

DEFAULT_RECURRENCE = "daily"
DEFAULT_BASE_TZ = "Asia/Bangkok"


@dataclass
class Category:
    id: int | None
    name: str
    sort_order: int = 0


@dataclass
class Vendor:
    id: int | None
    name: str
    category_id: int
    sort_order: int = 0


@dataclass
class Game:
    id: int | None
    name: str
    vendor_id: int
    reset_time: time  # Thai clock time
    active: bool = True
    sort_order: int = 0
    notes: str = ""
    recurrence: str = DEFAULT_RECURRENCE


@dataclass(frozen=True)
class DayRecord:
    sheet_day: date
    game_id: int
    status: Status
    source: Source
    updated_at: datetime


@dataclass
class AppState:
    sheet_day: date | None = None
    day_cutoff: time = time(7, 0)
    base_tz: str = DEFAULT_BASE_TZ
    backfill_gaps: bool = True
    dst_reminder: bool = True
    sweep_interval_seconds: int = 30
    due_soon_hours: int = 2
