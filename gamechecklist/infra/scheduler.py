"""Thin QTimer wrapper for the periodic auto-missed sweep."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QTimer


class Scheduler(QObject):
    def __init__(self, callback: Callable[[], None], interval_seconds: int = 30, parent=None):
        super().__init__(parent)
        self._callback = callback
        self._timer = QTimer(self)
        self._timer.setInterval(interval_seconds * 1000)
        self._timer.timeout.connect(self._callback)

    def start(self, run_now: bool = False) -> None:
        self._timer.start()
        if run_now:
            self._callback()

    def stop(self) -> None:
        self._timer.stop()

    def set_interval(self, seconds: int) -> None:
        self._timer.setInterval(seconds * 1000)
