from __future__ import annotations

from datetime import time

from ..domain.errors import ValidationError
from ..domain.models import AppState
from ..repository.base import Storage


class SettingsService:
    def __init__(self, storage: Storage):
        self.storage = storage

    def get(self) -> AppState:
        return self.storage.state.load()

    def update(
        self, *, day_cutoff: time | None = None, backfill_gaps: bool | None = None,
        dst_reminder: bool | None = None, sweep_interval_seconds: int | None = None,
        due_soon_hours: int | None = None,
    ) -> AppState:
        state = self.storage.state.load()
        if day_cutoff is not None:
            state.day_cutoff = day_cutoff
        if backfill_gaps is not None:
            state.backfill_gaps = backfill_gaps
        if dst_reminder is not None:
            state.dst_reminder = dst_reminder
        if sweep_interval_seconds is not None:
            if not 5 <= sweep_interval_seconds <= 3600:
                raise ValidationError("Check interval must be between 5 and 3600 seconds.")
            state.sweep_interval_seconds = sweep_interval_seconds
        if due_soon_hours is not None:
            if not 1 <= due_soon_hours <= 24:
                raise ValidationError("'Due soon' window must be between 1 and 24 hours.")
            state.due_soon_hours = due_soon_hours
        self.storage.state.save(state)
        return state
