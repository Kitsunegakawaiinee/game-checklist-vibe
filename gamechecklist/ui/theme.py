"""Colours and small display helpers. Each pair is (background, text), chosen
to stay readable in both light and dark system themes."""
from __future__ import annotations

from datetime import date

from ..domain.models import DisplayState, Status

DISPLAY_COLORS: dict[DisplayState, tuple[str, str]] = {
    DisplayState.CLEARED: ("#c8e6c9", "#1b5e20"),
    DisplayState.PARTIAL: ("#fff1a8", "#665200"),
    DisplayState.MISSED: ("#f8c9c4", "#8e1b10"),
    DisplayState.OVERDUE: ("#f4a9a0", "#6e0f06"),
    DisplayState.DUE_SOON: ("#ffd9a8", "#7a3b00"),
    DisplayState.PENDING: ("#e3e5e8", "#34383d"),
    DisplayState.UNTRACKED: ("#f1f2f3", "#6b7075"),
}

DISPLAY_LABELS: dict[DisplayState, str] = {
    DisplayState.CLEARED: "Cleared",
    DisplayState.PARTIAL: "Partial",
    DisplayState.MISSED: "Missed",
    DisplayState.OVERDUE: "Overdue",
    DisplayState.DUE_SOON: "Due soon",
    DisplayState.PENDING: "Pending",
    DisplayState.UNTRACKED: "Starts next day",
}

STATUS_COLORS: dict[Status, tuple[str, str]] = {
    Status.CLEARED: DISPLAY_COLORS[DisplayState.CLEARED],
    Status.PARTIAL: DISPLAY_COLORS[DisplayState.PARTIAL],
    Status.MISSED: DISPLAY_COLORS[DisplayState.MISSED],
    Status.PENDING: DISPLAY_COLORS[DisplayState.PENDING],
}

# Symbols too, so the heatmap does not rely on colour alone.
STATUS_SYMBOLS: dict[Status, str] = {
    Status.CLEARED: "\u2713",
    Status.PARTIAL: "\u25d0",
    Status.MISSED: "\u2715",
    Status.PENDING: "\u00b7",
}


def fmt_day(d: date) -> str:
    return f"{d:%b} {d.day}"


def fmt_day_long(d: date) -> str:
    return f"{d:%Y-%m-%d (%a)}"
