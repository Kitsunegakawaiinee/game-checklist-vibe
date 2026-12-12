from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QListWidget, QProgressBar, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..context import AppContext
from ..domain.day_rules import format_timedelta
from .common import guard
from .theme import fmt_day
from .widgets.heatmap import HeatmapWidget

UPCOMING_HOURS = 3


def _table(headers: list[str], min_height: int = 160) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    t.verticalHeader().setVisible(False)
    t.setMinimumHeight(min_height)
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for c in range(1, len(headers)):
        t.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
    return t


def _box(title: str, inner: QWidget | QHBoxLayout | QVBoxLayout) -> QGroupBox:
    box = QGroupBox(title)
    layout = QVBoxLayout(box)
    if isinstance(inner, QWidget):
        layout.addWidget(inner)
    else:
        layout.addLayout(inner)
    return box


class DashboardView(QWidget):
    changed = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx

        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.today_label = QLabel()
        self.today_label.setWordWrap(True)
        today = QVBoxLayout()
        today.addWidget(self.progress)
        today.addWidget(self.today_label)

        self.upcoming = QListWidget()
        self.upcoming.setMinimumHeight(110)

        self.missing = _table(["Game", "Vendor", "Days missed in a row", "Last cleared"], 180)
        self.stats_label = QLabel()
        self.stats_label.setWordWrap(True)
        self.vendors = _table(["Vendor", "Cleared", "Partial", "Missed", "Rate"], 140)
        stats = QVBoxLayout()
        stats.addWidget(self.stats_label)
        stats.addWidget(QLabel("Per vendor, last 30 days:"))
        stats.addWidget(self.vendors)

        self.days_combo = QComboBox()
        for d in (14, 30, 60):
            self.days_combo.addItem(f"Last {d} days", d)
        self.days_combo.currentIndexChanged.connect(lambda _i: self._refresh_heatmap())
        self.heatmap = HeatmapWidget()
        self.heatmap.setMinimumHeight(220)
        self.heatmap.statusEdit.connect(self._on_heatmap_edit)
        legend = QLabel("\u2713 cleared   \u25d0 partial   \u2715 missed   \u00b7 pending   (click a cell to edit)")
        legend.setStyleSheet("color: gray;")
        top = QHBoxLayout()
        top.addWidget(self.days_combo)
        top.addWidget(legend)
        top.addStretch(1)
        heat = QVBoxLayout()
        heat.addLayout(top)
        heat.addWidget(self.heatmap)

        inner = QWidget()
        grid = QGridLayout(inner)
        grid.addWidget(_box("Today", today), 0, 0)
        grid.addWidget(_box(f"Resets in the next {UPCOMING_HOURS} hours", self.upcoming), 0, 1)
        grid.addWidget(_box("Currently missing", self.missing), 1, 0)
        grid.addWidget(_box("Stats", stats), 1, 1)
        grid.addWidget(_box("History heatmap", heat), 2, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def refresh(self) -> None:
        stats = self.ctx.stats
        now = self.ctx.clock.now()

        s = stats.today_summary()
        self.progress.setMaximum(max(s.tracked, 1))
        self.progress.setValue(s.cleared)
        self.progress.setFormat(f"{s.cleared}/{s.tracked} cleared")
        self.today_label.setText(
            f"Partial {s.partial}  \u00b7  Missed {s.missed}  \u00b7  Pending {s.pending}  \u00b7  "
            f"Overdue {s.overdue}  \u00b7  Due soon {s.due_soon}"
            + (f"  \u00b7  Starts next day {s.untracked}" if s.untracked else "")
        )

        self.upcoming.clear()
        for row in stats.upcoming_resets(UPCOMING_HOURS):
            self.upcoming.addItem(
                f"{row.game.name}  \u2014  {row.deadline:%H:%M}  (in {format_timedelta(row.deadline - now)})"
            )
        if self.upcoming.count() == 0:
            self.upcoming.addItem("Nothing resets soon.")

        missing = stats.missing()
        self.missing.setRowCount(len(missing))
        for r, m in enumerate(missing):
            cells = [m.game.name, m.vendor.name, str(m.streak),
                     fmt_day(m.last_cleared) if m.last_cleared else "never"]
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if c == 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.missing.setItem(r, c, item)

        o = stats.overall()
        longest = f"{o.longest_streak} day(s)" + (f" ({o.longest_streak_game.name})" if o.longest_streak_game else "")
        self.stats_label.setText(
            f"Longest missed streak: {longest}\n"
            f"Misses in the last 7 days: {o.misses_7}   \u00b7   last 30 days: {o.misses_30}"
        )

        vendor_stats = stats.vendor_stats(30)
        self.vendors.setRowCount(len(vendor_stats))
        for r, v in enumerate(vendor_stats):
            rate = f"{v.rate:.0%}" if v.rate is not None else "\u2014"
            for c, text in enumerate([f"{v.category.name} \u203a {v.vendor.name}", str(v.cleared),
                                      str(v.partial), str(v.missed), rate]):
                self.vendors.setItem(r, c, QTableWidgetItem(text))

        self._refresh_heatmap()

    def _refresh_heatmap(self) -> None:
        self.heatmap.set_data(self.ctx.stats.heatmap(self.days_combo.currentData() or 14))

    def _on_heatmap_edit(self, game_id: int, day, status) -> None:
        guard(self, self.ctx.checklist.set_status, game_id, status, day)
        QTimer.singleShot(0, self.changed.emit)
