from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

import pytest

from gamechecklist.infra.clock import FakeClock
from gamechecklist.repository.sqlite_repo import SqliteStorage
from gamechecklist.services.checklist_service import ChecklistService
from gamechecklist.services.day_service import DayService
from gamechecklist.services.settings_service import SettingsService
from gamechecklist.services.stats_service import StatsService

TZ = timezone(timedelta(hours=7))


def dt(month, day, hour, minute=0, year=2026):
    return datetime(year, month, day, hour, minute, tzinfo=TZ)


@dataclass
class Env:
    storage: SqliteStorage
    clock: FakeClock
    checklist: ChecklistService
    day: DayService
    stats: StatsService
    settings: SettingsService

    def add(self, name="Game", reset=time(16, 0), vendor_id=None):
        if vendor_id is None:
            vendors = self.storage.games.list_vendors()
            if vendors:
                vendor_id = vendors[0].id
            else:
                cat = self.checklist.add_category("Cat")
                vendor_id = self.checklist.add_vendor("Vendor", cat.id).id
        return self.checklist.add_game(name, vendor_id, reset)


@pytest.fixture
def env():
    # Wed Apr 1 2026, 10:00 Thai: sheet day Apr 1
    storage = SqliteStorage(":memory:")
    clock = FakeClock(dt(4, 1, 10))
    checklist = ChecklistService(storage, clock)
    day = DayService(storage, clock)
    e = Env(storage, clock, checklist, day, StatsService(storage, clock, checklist), SettingsService(storage))
    day.ensure_initialized()
    yield e
    storage.close()
