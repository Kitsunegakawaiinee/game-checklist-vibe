from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QTabWidget, QVBoxLayout, QWidget,
)

from ..context import AppContext
from ..domain.errors import NewDayAvailableError
from ..infra.scheduler import Scheduler
from .checklist_view import ChecklistView
from .common import confirm, guard
from .dashboard_view import DashboardView
from .dialogs import SettingsDialog
from .focus_view import FocusView
from .manage_view import ManageView
from .theme import fmt_day, fmt_day_long


class _Banner(QFrame):
    def __init__(self, color: str, button_text: str | None = None):
        super().__init__()
        self.setStyleSheet(f"QFrame {{ background:{color}; border-radius:4px; }} QLabel {{ color:#2b2b2b; }}")
        layout = QHBoxLayout(self)
        self.label = QLabel()
        self.label.setWordWrap(True)
        layout.addWidget(self.label, 1)
        self.button = QPushButton(button_text) if button_text else None
        if self.button:
            layout.addWidget(self.button)
        self.dismiss = QPushButton("Dismiss")
        layout.addWidget(self.dismiss)
        self.hide()


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle("Game Daily Checklist")
        self.resize(1050, 700)
        self._dismissed_dst: set = set()

        # header
        self.day_label = QLabel()
        font = QFont()
        font.setPointSize(16)
        font.setBold(True)
        self.day_label.setFont(font)
        self.clock_label = QLabel()
        self.clock_label.setStyleSheet("color: gray;")
        self.reset_btn = QPushButton("Reset today")
        self.next_btn = QPushButton("Next day \u25b6")
        self.settings_btn = QPushButton("Settings")
        self.reset_btn.clicked.connect(self.on_reset_today)
        self.next_btn.clicked.connect(self.on_next_day)
        self.settings_btn.clicked.connect(self.on_settings)

        head = QHBoxLayout()
        title = QVBoxLayout()
        title.addWidget(self.day_label)
        title.addWidget(self.clock_label)
        head.addLayout(title)
        head.addStretch(1)
        for b in (self.reset_btn, self.next_btn, self.settings_btn):
            head.addWidget(b)

        self.progress = QProgressBar()
        self.summary_label = QLabel()

        # banners
        self.new_day_banner = _Banner("#ffe08a", "Next day")
        self.new_day_banner.button.clicked.connect(self.on_next_day)
        self.new_day_banner.dismiss.hide()
        self.dst_banner = _Banner("#bfdcff")
        self.dst_banner.dismiss.clicked.connect(self._dismiss_dst)

        # tabs
        self.checklist_view = ChecklistView(ctx)
        self.focus_view = FocusView(ctx)
        self.dashboard_view = DashboardView(ctx)
        self.manage_view = ManageView(ctx)
        self.views = [self.checklist_view, self.focus_view, self.dashboard_view, self.manage_view]
        self.tabs = QTabWidget()
        for view, name in zip(self.views, ("Checklist", "Focus", "Dashboard", "Manage")):
            self.tabs.addTab(view, name)
            view.changed.connect(self.refresh_all)
        self.tabs.currentChanged.connect(lambda _i: self.refresh_all())

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(head)
        row = QHBoxLayout()
        row.addWidget(self.progress, 2)
        row.addWidget(self.summary_label, 3)
        layout.addLayout(row)
        layout.addWidget(self.new_day_banner)
        layout.addWidget(self.dst_banner)
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

        state = ctx.settings.get()
        self.scheduler = Scheduler(self.on_tick, state.sweep_interval_seconds, self)
        self.refresh_all()
        self.scheduler.start(run_now=True)

    # ----------------------------------------------------------- refresh
    def refresh_all(self) -> None:
        ctx = self.ctx
        sheet_day = ctx.checklist.sheet_day()
        now = ctx.clock.now()
        self.day_label.setText(f"Sheet day: {fmt_day_long(sheet_day)}")
        self.clock_label.setText(f"Now {now:%a %H:%M} Thai time (UTC{now:%z})")

        s = ctx.stats.today_summary()
        self.progress.setMaximum(max(s.tracked, 1))
        self.progress.setValue(s.cleared)
        self.progress.setFormat(f"{s.cleared}/{s.tracked} cleared")
        self.summary_label.setText(
            f"{s.partial} partial \u00b7 {s.missed} missed \u00b7 {s.overdue} overdue \u00b7 {s.due_soon} due soon"
        )

        if ctx.day.new_day_available():
            target = ctx.day.clock_day()
            cutoff = ctx.settings.get().day_cutoff
            self.new_day_banner.label.setText(
                f"New day available: it is past {cutoff:%H:%M}. Press Next day to start {fmt_day(target)}."
            )
            self.new_day_banner.show()
        else:
            self.new_day_banner.hide()

        reminders = [r for r in ctx.day.dst_reminders() if (r.region, r.day) not in self._dismissed_dst]
        if reminders:
            self._current_dst = reminders
            self.dst_banner.label.setText("Daylight saving: " + "  ".join(r.message for r in reminders))
            self.dst_banner.show()
        else:
            self.dst_banner.hide()

        # Only rebuild the visible tab; others refresh when selected.
        current = self.tabs.currentWidget()
        if hasattr(current, "refresh"):
            current.refresh()

    def _dismiss_dst(self) -> None:
        for r in getattr(self, "_current_dst", []):
            self._dismissed_dst.add((r.region, r.day))
        self.dst_banner.hide()

    def on_tick(self) -> None:
        try:
            self.ctx.day.sweep()
        except Exception as exc:  # keep the timer alive no matter what
            self.statusBar().showMessage(f"Auto-missed check failed: {exc}", 10000)
        if self.ctx.backup:
            try:
                self.ctx.backup.backup_if_needed(self.ctx.clock.now().date())
            except Exception as exc:
                self.statusBar().showMessage(f"Backup failed: {exc}", 10000)
        if QApplication.activePopupWidget() is None:   # don't rebuild under an open menu
            self.refresh_all()

    # ----------------------------------------------------------- buttons
    def on_reset_today(self) -> None:
        preview = self.ctx.day.preview_reset_today()
        if preview.stale:
            box = QMessageBox(self)
            box.setWindowTitle("Reset today")
            box.setText(
                f"The sheet is on {fmt_day(preview.sheet_day)} but the clock says "
                f"{fmt_day(preview.clock_day)}.\n\nUse Next day instead? Resetting now would wipe "
                f"{fmt_day(preview.sheet_day)}."
            )
            next_btn = box.addButton("Next day instead", QMessageBox.ButtonRole.AcceptRole)
            old_btn = box.addButton(f"Reset {fmt_day(preview.sheet_day)} anyway", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            if box.clickedButton() is next_btn:
                self.on_next_day()
                return
            if box.clickedButton() is not old_btn:
                return
            allow_stale = True
        else:
            text = f"Set all {preview.game_count} game(s) to pending for {fmt_day(preview.sheet_day)}?"
            if preview.past_deadline:
                text += (
                    f"\n\n{preview.past_deadline} game(s) are already past their reset time and "
                    "will be marked missed again automatically."
                )
            if not confirm(self, "Reset today", text):
                return
            allow_stale = False
        ok, count = guard(self, self.ctx.day.reset_today, allow_stale)
        if ok:
            self.statusBar().showMessage(f"Reset {count} game(s) to pending.", 5000)
            self.on_tick()

    def on_next_day(self) -> None:
        preview = self.ctx.day.preview_next_day()
        if not preview.available:
            QMessageBox.information(
                self, "Next day",
                f"Still {fmt_day(preview.current_day)} until {preview.available_at:%H:%M}.",
            )
            return
        text = f"Move from {fmt_day(preview.current_day)} to {fmt_day(preview.target_day)}?\n\n"
        text += f"{preview.will_miss} game(s) still pending will be recorded as missed."
        if preview.gap_days and preview.backfill:
            text += f"\n{preview.gap_days} skipped day(s) will also be filled in as missed."
        if not confirm(self, "Next day", text):
            return
        ok, result = guard(self, self.ctx.day.next_day)
        if ok:
            self.statusBar().showMessage(result.message, 8000)
            self.on_tick()

    def on_settings(self) -> None:
        dlg = SettingsDialog(self, self.ctx.settings.get())
        if dlg.exec() != SettingsDialog.DialogCode.Accepted:
            return
        ok, state = guard(self, self.ctx.settings.update, **dlg.values())
        if ok:
            self.scheduler.set_interval(state.sweep_interval_seconds)
            self.refresh_all()

    def closeEvent(self, event) -> None:
        self.scheduler.stop()
        self.ctx.storage.close()
        super().closeEvent(event)
