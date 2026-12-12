"""Errors that are safe to show to the user as-is."""
from __future__ import annotations

from datetime import date


class AppError(Exception):
    """Base class for errors the UI shows in a dialog."""


class ValidationError(AppError):
    pass


class DuplicateNameError(AppError):
    pass


class NotFoundError(AppError):
    pass


class NewDayAvailableError(AppError):
    """Raised by reset_today when the clock is already on a newer sheet day."""

    def __init__(self, sheet_day: date, clock_day: date):
        super().__init__(
            f"The sheet is on {sheet_day.isoformat()} but the clock says "
            f"{clock_day.isoformat()}. Use Next day instead."
        )
        self.sheet_day = sheet_day
        self.clock_day = clock_day
