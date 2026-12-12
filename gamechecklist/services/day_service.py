"""Sheet-day lifecycle: auto-missed sweep, Reset today, Next day."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from ..domain import day_rules, dst
from ..domain.errors import NewDayAvailableError
from ..domain.models import DayRecord, Game, Source, Status
from ..infra.clock import Clock
from ..repository.base import Storage

MAX_BACKFILL_DAYS = 366  # safety cap when the app was closed for a very long time


@dataclass(frozen=True)
class NextDayPreview:
    available: bool
    current_day: date
    target_day: date
    available_at: datetime  # when the next sheet day starts
    will_miss: int  # pending games on the current day that become missed
    gap_days: int  # whole skipped days that will be filled as missed
    backfill: bool


@dataclass(frozen=True)
class NextDayResult:
    moved: bool
    old_day: date
    new_day: date
    closed_missed: int
    backfilled_days: int
    message: str


@dataclass(frozen=True)
class ResetPreview:
    sheet_day: date
    clock_day: date
    stale: bool  # the clock is already on a newer sheet day
    game_count: int
    past_deadline: int  # games the sweep will mark missed again right away


class DayService:
    def __init__(self, storage: Storage, clock: Clock):
        self.storage = storage
        self.clock = clock

    # ------------------------------------------------------------ helpers
    def _active_games(self) -> list[Game]:
        return self.storage.games.list_games(active_only=True)

    def _open_day(self, day: date, now: datetime) -> int:
        """Create pending rows (source=auto) for active games lacking one."""
        existing = {r.game_id for r in self.storage.day_log.list_for_day(day)}
        rows = [
            DayRecord(day, g.id, Status.PENDING, Source.AUTO, now)
            for g in self._active_games() if g.id not in existing
        ]
        self.storage.day_log.upsert_many(rows)
        return len(rows)

    def clock_day(self) -> date:
        state = self.storage.state.load()
        return day_rules.sheet_day(self.clock.now(), state.day_cutoff)

    # --------------------------------------------------------- lifecycle
    def ensure_initialized(self) -> date:
        """First run: set the sheet day from the clock and open it."""
        state = self.storage.state.load()
        if state.sheet_day is None:
            now = self.clock.now()
            with self.storage.transaction():
                state.sheet_day = day_rules.sheet_day(now, state.day_cutoff)
                self.storage.state.save(state)
                self._open_day(state.sheet_day, now)
        return state.sheet_day

    def new_day_available(self) -> bool:
        state = self.storage.state.load()
        return state.sheet_day is not None and self.clock_day() > state.sheet_day

    # ------------------------------------------------------------- sweep
    def sweep(self) -> list[int]:
        """Mark pending games past their deadline as missed (source=auto).

        Only rows the system opened (pending + auto) are swept: a status the
        user set by hand is never overridden. Partial is never touched.
        """
        state = self.storage.state.load()
        day = state.sheet_day or self.ensure_initialized()
        now = self.clock.now()
        games = {g.id: g for g in self._active_games()}
        changed: list[DayRecord] = []
        for rec in self.storage.day_log.list_for_day(day):
            if rec.status is not Status.PENDING or rec.source is not Source.AUTO:
                continue
            game = games.get(rec.game_id)
            if game is None:
                continue
            if now >= day_rules.deadline(game.reset_time, day, state.day_cutoff, self.clock.tz):
                changed.append(DayRecord(day, game.id, Status.MISSED, Source.AUTO, now))
        self.storage.day_log.upsert_many(changed)
        return [r.game_id for r in changed]

    # ------------------------------------------------------- reset today
    def preview_reset_today(self) -> ResetPreview:
        state = self.storage.state.load()
        day = state.sheet_day or self.ensure_initialized()
        now = self.clock.now()
        games = self._active_games()
        past = sum(
            1 for g in games
            if now >= day_rules.deadline(g.reset_time, day, state.day_cutoff, self.clock.tz)
        )
        clock_day = self.clock_day()
        return ResetPreview(day, clock_day, clock_day > day, len(games), past)

    def reset_today(self, allow_stale: bool = False) -> int:
        """Set every active game to pending for the current sheet day."""
        state = self.storage.state.load()
        day = state.sheet_day or self.ensure_initialized()
        clock_day = self.clock_day()
        if clock_day > day and not allow_stale:
            raise NewDayAvailableError(day, clock_day)
        now = self.clock.now()
        rows = [DayRecord(day, g.id, Status.PENDING, Source.AUTO, now) for g in self._active_games()]
        self.storage.day_log.upsert_many(rows)
        return len(rows)

    # ---------------------------------------------------------- next day
    def preview_next_day(self) -> NextDayPreview:
        state = self.storage.state.load()
        current = state.sheet_day or self.ensure_initialized()
        target = self.clock_day()
        available_at = day_rules.window_end(current, state.day_cutoff, self.clock.tz)
        if target <= current:
            return NextDayPreview(False, current, current, available_at, 0, 0, state.backfill_gaps)
        will_miss = sum(
            1 for r in self.storage.day_log.list_for_day(current) if r.status is Status.PENDING
        )
        gap = min(max((target - current).days - 1, 0), MAX_BACKFILL_DAYS)
        return NextDayPreview(True, current, target, available_at, will_miss, gap, state.backfill_gaps)

    def next_day(self) -> NextDayResult:
        preview = self.preview_next_day()
        if not preview.available:
            return NextDayResult(
                False, preview.current_day, preview.current_day, 0, 0,
                f"Still {preview.current_day:%b} {preview.current_day.day} "
                f"until {preview.available_at:%H:%M}.",
            )
        state = self.storage.state.load()
        current, target = preview.current_day, preview.target_day
        now = self.clock.now()
        active = self._active_games()
        with self.storage.transaction():
            # 1. close the old day: anything still pending is missed
            closed = [
                DayRecord(current, r.game_id, Status.MISSED, Source.AUTO, now)
                for r in self.storage.day_log.list_for_day(current)
                if r.status is Status.PENDING
            ]
            self.storage.day_log.upsert_many(closed)

            # 2. fill whole skipped days as missed (optional)
            filled = 0
            if state.backfill_gaps and preview.gap_days:
                first = target - timedelta(days=preview.gap_days)
                have = {
                    (r.sheet_day, r.game_id)
                    for r in self.storage.day_log.list_range(first, target - timedelta(days=1))
                }
                rows = []
                for offset in range(preview.gap_days):
                    day = first + timedelta(days=offset)
                    rows += [
                        DayRecord(day, g.id, Status.MISSED, Source.AUTO, now)
                        for g in active if (day, g.id) not in have
                    ]
                self.storage.day_log.upsert_many(rows)
                filled = preview.gap_days

            # 3. open the new day and move the header
            self._open_day(target, now)
            state.sheet_day = target
            self.storage.state.save(state)
        return NextDayResult(
            True, current, target, len(closed), filled,
            f"Moved to {target:%b} {target.day}. {len(closed)} game(s) recorded as missed.",
        )

    # --------------------------------------------------------------- DST
    def dst_reminders(self) -> list[dst.DstChange]:
        if not self.storage.state.load().dst_reminder:
            return []
        return dst.active_reminders(self.clock.now().date())
