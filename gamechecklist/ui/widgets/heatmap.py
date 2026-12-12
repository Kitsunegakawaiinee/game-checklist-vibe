from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QCursor
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QMenu, QTableWidget, QTableWidgetItem

from ...domain.models import Status
from ...services.stats_service import Heatmap
from ..theme import STATUS_COLORS, STATUS_SYMBOLS, fmt_day


class HeatmapWidget(QTableWidget):
    """Game x day grid. Click a cell to edit that day's status."""

    statusEdit = Signal(int, object, object)  # game_id, day, Status

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.verticalHeader().setDefaultSectionSize(26)
        self.horizontalHeader().setMinimumSectionSize(34)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._days: list[date] = []
        self._game_ids: list[int] = []
        self.cellClicked.connect(self._on_click)

    def set_data(self, heatmap: Heatmap) -> None:
        self._days = heatmap.days
        self._game_ids = [g.id for g, _ in heatmap.games]
        self.clear()
        self.setRowCount(len(heatmap.games))
        self.setColumnCount(len(heatmap.days))
        self.setHorizontalHeaderLabels([f"{d.month}/{d.day}" for d in heatmap.days])
        self.setVerticalHeaderLabels([g.name for g, _ in heatmap.games])
        for r, (game, vendor) in enumerate(heatmap.games):
            for c, day in enumerate(heatmap.days):
                status = heatmap.cells.get((game.id, day))
                item = QTableWidgetItem(STATUS_SYMBOLS[status] if status else "")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if status:
                    bg, fg = STATUS_COLORS[status]
                    item.setBackground(QBrush(QColor(bg)))
                    item.setForeground(QBrush(QColor(fg)))
                label = status.label if status else "no record"
                item.setToolTip(f"{vendor.name} \u2014 {game.name}\n{fmt_day(day)}: {label}\n(click to edit)")
                self.setItem(r, c, item)
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().maximum())

    def _on_click(self, row: int, col: int) -> None:
        menu = QMenu(self)
        actions = {menu.addAction(f"Set {s.label}"): s for s in Status}
        chosen = menu.exec(QCursor.pos())
        if chosen in actions:
            self.statusEdit.emit(self._game_ids[row], self._days[col], actions[chosen])
