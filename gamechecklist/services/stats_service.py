"""Dashboard queries. Read-only."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from ..domain import streaks
from ..domain.models import Category, DisplayState, Game, Status, Vendor
from ..infra.clock import Clock
from ..repository.base import Storage
from .checklist_service import BoardRow, ChecklistService


@dataclass(frozen=True)
class TodaySummary:
    tracked: int
    cleared: int
    partial: int
    missed: int
    pending: int
    overdue: int
    due_soon: int
    untracked: int


@dataclass(frozen=True)
class MissingEntry:
    game: Game
    vendor: Vendor
    category: Category
    streak: int
    last_cleared: date | None


@dataclass(frozen=True)
class OverallStats:
    longest_streak: int
    longest_streak_game: Game | None
    misses_7: int
    misses_30: int


@dataclass(frozen=True)
class VendorStats:
    vendor: Vendor
    category: Category
    cleared: int
    partial: int
    missed: int

    @property
    def rate(self) -> float | None:
        resolved = self.cleared + self.partial + self.missed
        return self.cleared / resolved if resolved else None


@dataclass(frozen=True)
class Heatmap:
    days: list[date]
    games: list[tuple[Game, Vendor]]
    cells: dict[tuple[int, date], Status]


class StatsService:
    def __init__(self, storage: Storage, clock: Clock, checklist: ChecklistService):
        self.storage = storage
        self.clock = clock
        self.checklist = checklist

    def _history(self) -> dict[int, dict[date, Status]]:
        hist: dict[int, dict[date, Status]] = defaultdict(dict)
        for rec in self.storage.day_log.list_range():
            hist[rec.game_id][rec.sheet_day] = rec.status
        return hist

    # ------------------------------------------------------------ today
    def today_summary(self) -> TodaySummary:
        rows = self.checklist.board()
        count = lambda pred: sum(1 for r in rows if pred(r))  # noqa: E731
        return TodaySummary(
            tracked=count(lambda r: r.status is not None),
            cleared=count(lambda r: r.status is Status.CLEARED),
            partial=count(lambda r: r.status is Status.PARTIAL),
            missed=count(lambda r: r.status is Status.MISSED),
            pending=count(lambda r: r.status is Status.PENDING),
            overdue=count(lambda r: r.display is DisplayState.OVERDUE),
            due_soon=count(lambda r: r.display is DisplayState.DUE_SOON),
            untracked=count(lambda r: r.status is None),
        )

    def upcoming_resets(self, hours: int = 3) -> list[BoardRow]:
        now = self.clock.now()
        limit = now + timedelta(hours=hours)
        rows = [
            r for r in self.checklist.board()
            if r.status is Status.PENDING and now < r.deadline <= limit
        ]
        rows.sort(key=lambda r: r.deadline)
        return rows

    # --------------------------------------------------------- missing
    def missing(self) -> list[MissingEntry]:
        """Games on a current missed streak, worst first."""
        hist = self._history()
        out = []
        for row in self.checklist.board():
            h = hist.get(row.game.id, {})
            streak = streaks.current_missed_streak(h)
            if streak > 0:
                out.append(MissingEntry(row.game, row.vendor, row.category, streak, streaks.last_cleared(h)))
        out.sort(key=lambda e: (-e.streak, e.game.name.lower()))
        return out

    def overall(self) -> OverallStats:
        hist = self._history()
        end = self.checklist.sheet_day()
        best, best_game = 0, None
        m7 = m30 = 0
        for row in self.checklist.board():
            h = hist.get(row.game.id, {})
            longest = streaks.longest_missed_streak(h)
            if longest > best:
                best, best_game = longest, row.game
            m7 += streaks.misses_in_window(h, end, 7)
            m30 += streaks.misses_in_window(h, end, 30)
        return OverallStats(best, best_game, m7, m30)

    def vendor_stats(self, days: int = 30) -> list[VendorStats]:
        hist = self._history()
        end = self.checklist.sheet_day()
        start = end - timedelta(days=days - 1)
        totals: dict[int, list] = {}
        for row in self.checklist.board():
            entry = totals.setdefault(row.vendor.id, [row.vendor, row.category, 0, 0, 0])
            counts = streaks.status_counts(hist.get(row.game.id, {}), start, end)
            entry[2] += counts[Status.CLEARED]
            entry[3] += counts[Status.PARTIAL]
            entry[4] += counts[Status.MISSED]
        return [VendorStats(*v) for v in totals.values()]

    # --------------------------------------------------------- heatmap
    def heatmap(self, days: int = 14) -> Heatmap:
        end = self.checklist.sheet_day()
        day_list = [end - timedelta(days=days - 1 - i) for i in range(days)]
        rows = self.checklist.board()
        cells = {
            (r.game_id, r.sheet_day): r.status
            for r in self.storage.day_log.list_range(day_list[0], end)
        }
        return Heatmap(day_list, [(r.game, r.vendor) for r in rows], cells)
