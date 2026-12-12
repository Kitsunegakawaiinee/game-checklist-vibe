"""Composition root: wires storage, clock and services together."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .infra.autosave import BackupManager
from .infra.clock import Clock, SystemClock, resolve_tz
from .repository.base import Storage
from .repository.sqlite_repo import SqliteStorage
from .services.checklist_service import ChecklistService
from .services.day_service import DayService
from .services.settings_service import SettingsService
from .services.stats_service import StatsService


@dataclass
class AppContext:
    storage: Storage
    clock: Clock
    checklist: ChecklistService
    day: DayService
    stats: StatsService
    settings: SettingsService
    backup: BackupManager | None = None


def build_context(db_path: str | Path = ":memory:", clock: Clock | None = None) -> AppContext:
    storage = SqliteStorage(db_path)
    if clock is None:
        clock = SystemClock(resolve_tz(storage.state.load().base_tz))
    checklist = ChecklistService(storage, clock)
    ctx = AppContext(
        storage=storage,
        clock=clock,
        checklist=checklist,
        day=DayService(storage, clock),
        stats=StatsService(storage, clock, checklist),
        settings=SettingsService(storage),
        backup=BackupManager(Path(db_path)) if str(db_path) != ":memory:" else None,
    )
    ctx.day.ensure_initialized()
    return ctx
