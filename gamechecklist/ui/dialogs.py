"""Dialogs and the add/edit flows shared by the Checklist and Manage tabs."""
from __future__ import annotations

from datetime import time

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QInputDialog,
    QLineEdit, QMessageBox, QSpinBox, QTimeEdit,
)

from ..context import AppContext
from .common import guard


def _to_time(qt: QTime) -> time:
    return time(qt.hour(), qt.minute())


def _to_qtime(t: time) -> QTime:
    return QTime(t.hour, t.minute)


def prompt_text(parent, title: str, label: str, text: str = "") -> str | None:
    value, ok = QInputDialog.getText(parent, title, label, text=text)
    return value if ok else None


class VendorDialog(QDialog):
    def __init__(self, parent, categories: list[tuple[int, str]], name: str = "", category_id: int | None = None):
        super().__init__(parent)
        self.setWindowTitle("Vendor")
        self.name = QLineEdit(name)
        self.category = QComboBox()
        for cid, cname in categories:
            self.category.addItem(cname, cid)
        if category_id is not None:
            self.category.setCurrentIndex(max(0, self.category.findData(category_id)))
        form = QFormLayout(self)
        form.addRow("Vendor name", self.name)
        form.addRow("Category", self.category)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self) -> tuple[str, int]:
        return self.name.text(), self.category.currentData()


class GameDialog(QDialog):
    def __init__(self, parent, vendors: list[tuple[int, str]], *, name="", vendor_id=None,
                 reset: time = time(4, 0), notes="", editing=False):
        super().__init__(parent)
        self.setWindowTitle("Edit game" if editing else "Add game")
        self.name = QLineEdit(name)
        self.vendor = QComboBox()
        for vid, label in vendors:
            self.vendor.addItem(label, vid)
        if vendor_id is not None:
            self.vendor.setCurrentIndex(max(0, self.vendor.findData(vendor_id)))
        self.reset = QTimeEdit(_to_qtime(reset))
        self.reset.setDisplayFormat("HH:mm")
        self.notes = QLineEdit(notes)
        self.notes.setPlaceholderText("e.g. US server, check in Mar/Nov")
        form = QFormLayout(self)
        form.addRow("Game name", self.name)
        form.addRow("Vendor", self.vendor)
        form.addRow("Resets at (Thai time)", self.reset)
        form.addRow("Notes", self.notes)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self) -> dict:
        return {
            "name": self.name.text(),
            "vendor_id": self.vendor.currentData(),
            "reset_time": _to_time(self.reset.time()),
            "notes": self.notes.text(),
        }


class SettingsDialog(QDialog):
    def __init__(self, parent, state):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.cutoff = QTimeEdit(_to_qtime(state.day_cutoff))
        self.cutoff.setDisplayFormat("HH:mm")
        self.backfill = QCheckBox("Fill skipped days as missed when pressing Next day")
        self.backfill.setChecked(state.backfill_gaps)
        self.dst = QCheckBox("Show daylight-saving reminder banner")
        self.dst.setChecked(state.dst_reminder)
        self.interval = QSpinBox()
        self.interval.setRange(5, 3600)
        self.interval.setSuffix(" s")
        self.interval.setValue(state.sweep_interval_seconds)
        self.due_soon = QSpinBox()
        self.due_soon.setRange(1, 24)
        self.due_soon.setSuffix(" h")
        self.due_soon.setValue(state.due_soon_hours)
        form = QFormLayout(self)
        form.addRow("New day starts at (Thai time)", self.cutoff)
        form.addRow("Auto-missed check every", self.interval)
        form.addRow("'Due soon' window", self.due_soon)
        form.addRow(self.backfill)
        form.addRow(self.dst)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self) -> dict:
        return {
            "day_cutoff": _to_time(self.cutoff.time()),
            "backfill_gaps": self.backfill.isChecked(),
            "dst_reminder": self.dst.isChecked(),
            "sweep_interval_seconds": self.interval.value(),
            "due_soon_hours": self.due_soon.value(),
        }


# ---------------------------------------------------------------- flows
def add_category(parent, ctx: AppContext) -> bool:
    name = prompt_text(parent, "Add category", "Category name")
    if name is None:
        return False
    ok, _ = guard(parent, ctx.checklist.add_category, name)
    return ok


def rename_category(parent, ctx: AppContext, category_id: int, current: str) -> bool:
    name = prompt_text(parent, "Rename category", "Category name", current)
    if name is None:
        return False
    ok, _ = guard(parent, ctx.checklist.rename_category, category_id, name)
    return ok


def _category_choices(ctx: AppContext) -> list[tuple[int, str]]:
    return [(c.id, c.name) for c in ctx.checklist.categories()]


def add_vendor(parent, ctx: AppContext, category_id: int | None = None) -> bool:
    cats = _category_choices(ctx)
    if not cats:
        QMessageBox.information(parent, "Add vendor", "Add a category first.")
        return False
    dlg = VendorDialog(parent, cats, category_id=category_id)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    name, cid = dlg.values()
    ok, _ = guard(parent, ctx.checklist.add_vendor, name, cid)
    return ok


def edit_vendor(parent, ctx: AppContext, vendor_id: int) -> bool:
    vendor = ctx.storage.games.get_vendor(vendor_id)
    if vendor is None:
        return False
    dlg = VendorDialog(parent, _category_choices(ctx), vendor.name, vendor.category_id)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    name, cid = dlg.values()
    ok, _ = guard(parent, ctx.checklist.update_vendor, vendor_id, name, cid)
    return ok


def add_game(parent, ctx: AppContext, vendor_id: int | None = None) -> bool:
    vendors = ctx.checklist.vendor_choices()
    if not vendors:
        QMessageBox.information(parent, "Add game", "Add a category and a vendor first.")
        return False
    dlg = GameDialog(parent, vendors, vendor_id=vendor_id)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    v = dlg.values()
    ok, _ = guard(parent, ctx.checklist.add_game, v["name"], v["vendor_id"], v["reset_time"], v["notes"])
    return ok


def edit_game(parent, ctx: AppContext, game_id: int) -> bool:
    game = ctx.storage.games.get_game(game_id)
    if game is None:
        return False
    dlg = GameDialog(parent, ctx.checklist.vendor_choices(), name=game.name, vendor_id=game.vendor_id,
                     reset=game.reset_time, notes=game.notes, editing=True)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    ok, _ = guard(parent, ctx.checklist.update_game, game_id, **dlg.values())
    return ok
