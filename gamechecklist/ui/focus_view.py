from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..context import AppContext
from ..domain.models import DisplayState
from .common import guard
from .formatting import status_text, time_left_text
from .widgets.status_button import StatusButton


class FocusView(QWidget):
    """Only the games you still have to play (pending or partial), nearest deadline first."""

    changed = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.empty = QLabel("Nothing left to play for this sheet day.")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setStyleSheet("font-size: 16px; color: gray; padding: 40px;")

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Game", "Vendor", "Resets (Thai)", "Time left", "Status"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)

        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addWidget(self.empty)

    def refresh(self) -> None:
        rows = self.ctx.checklist.focus()
        now = self.ctx.clock.now()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            urgent = row.display in (DisplayState.OVERDUE, DisplayState.DUE_SOON)
            cells = [
                row.game.name, row.vendor.name, f"{row.deadline:%a %H:%M}", time_left_text(row, now),
            ]
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if urgent and c == 3:
                    item.setForeground(Qt.GlobalColor.red)
                self.table.setItem(r, c, item)
            button = StatusButton(row.game.id)
            button.apply(row.display, status_text(row))
            button.statusChosen.connect(self._on_status_chosen)
            self.table.setCellWidget(r, 4, button)
        self.table.setVisible(bool(rows))
        self.empty.setVisible(not rows)

    def _on_status_chosen(self, game_id: int, status) -> None:
        guard(self, self.ctx.checklist.set_status, game_id, status)
        QTimer.singleShot(0, self.changed.emit)   # deferred: the button is about to be rebuilt
