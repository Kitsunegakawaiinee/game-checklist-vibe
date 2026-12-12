from __future__ import annotations

from datetime import date

from ..domain import day_rules
from ..domain.models import DayRecord, Game, Source, Status
from ..infra.clock import Clock
from ..repository.base import Storage


def current_sheet_day(storage: Storage, clock: Clock) -> date:
    """The app's sheet day (only changes via Reset/Next day), else the clock's."""
    state = storage.state.load()
    return state.sheet_day or day_rules.sheet_day(clock.now(), state.day_cutoff)


def ensure_row_for_new_game(storage: Storage, clock: Clock, game: Game) -> None:
    """Start tracking a game today, but only if its deadline hasn't already passed.

    A game added after today's deadline starts counting on the next sheet day,
    so it is not instantly marked missed.
    """
    state = storage.state.load()
    day = state.sheet_day
    if day is None or game.id is None:
        return
    if storage.day_log.get(day, game.id) is not None:
        return
    now = clock.now()
    if now < day_rules.deadline(game.reset_time, day, state.day_cutoff, clock.tz):
        storage.day_log.upsert(DayRecord(day, game.id, Status.PENDING, Source.AUTO, now))
