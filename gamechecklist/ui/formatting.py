from __future__ import annotations

from datetime import datetime

from ..domain.day_rules import format_timedelta
from ..domain.models import DisplayState, Source, Status
from ..services.checklist_service import BoardRow
from .theme import DISPLAY_LABELS


def status_text(row: BoardRow) -> str:
    text = DISPLAY_LABELS[row.display]
    if row.display is DisplayState.MISSED and row.source is Source.AUTO:
        text += " (auto)"
    return text


def time_left_text(row: BoardRow, now: datetime) -> str:
    """Countdown for games that are still open; reset clock time otherwise."""
    if row.status is None:
        return "\u2014"
    if row.status in (Status.PENDING, Status.PARTIAL):
        if now >= row.deadline:
            return f"overdue {format_timedelta(now - row.deadline)}"
        return f"{format_timedelta(row.deadline - now)} left"
    return f"reset {row.deadline:%a %H:%M}"
