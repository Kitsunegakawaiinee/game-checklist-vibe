from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QGroupBox, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget,
)

from ..context import AppContext
from . import dialogs
from .common import confirm, guard


class _Column(QGroupBox):
    """A list with a row of buttons underneath."""

    def __init__(self, title: str):
        super().__init__(title)
        self.list = QListWidget()
        self.buttons = QHBoxLayout()
        layout = QVBoxLayout(self)
        layout.addWidget(self.list)
        layout.addLayout(self.buttons)

    def button(self, text: str, slot) -> QPushButton:
        btn = QPushButton(text)
        btn.clicked.connect(slot)
        self.buttons.addWidget(btn)
        return btn

    def selected_id(self) -> int | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def select(self, ident: int | None) -> None:
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) == ident:
                self.list.setCurrentRow(i)
                return
        if self.list.count():
            self.list.setCurrentRow(0)


class ManageView(QWidget):
    """Add, edit, archive, delete and reorder categories, vendors and games."""

    changed = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._loading = False

        self.cats = _Column("Categories")
        self.cats.button("Add", self._add_cat)
        self.cats.button("Rename", self._rename_cat)
        self.cats.button("Delete", self._delete_cat)
        self.cats.button("\u25b2", lambda: self._move("category", self.cats))
        self.cats.button("\u25bc", lambda: self._move("category", self.cats, +1))

        self.vendors = _Column("Vendors")
        self.vendors.button("Add", self._add_vendor)
        self.vendors.button("Edit", self._edit_vendor)
        self.vendors.button("Delete", self._delete_vendor)
        self.vendors.button("\u25b2", lambda: self._move("vendor", self.vendors))
        self.vendors.button("\u25bc", lambda: self._move("vendor", self.vendors, +1))

        self.games = _Column("Games")
        self.games.button("Add", self._add_game)
        self.games.button("Edit", self._edit_game)
        self.archive_btn = self.games.button("Archive / Restore", self._toggle_archive)
        self.games.button("Delete", self._delete_game)
        self.games.button("\u25b2", lambda: self._move("game", self.games))
        self.games.button("\u25bc", lambda: self._move("game", self.games, +1))
        self.show_archived = QCheckBox("Show archived")
        self.show_archived.toggled.connect(lambda _c: self.refresh())
        self.games.layout().addWidget(self.show_archived)

        self.cats.list.currentItemChanged.connect(lambda *_: self._on_cat_changed())
        self.vendors.list.currentItemChanged.connect(lambda *_: self._on_vendor_changed())

        row = QHBoxLayout(self)
        row.addWidget(self.cats, 1)
        row.addWidget(self.vendors, 1)
        row.addWidget(self.games, 2)

    # ------------------------------------------------------------ refresh
    def refresh(self) -> None:
        keep_cat, keep_ven, keep_game = self.cats.selected_id(), self.vendors.selected_id(), self.games.selected_id()
        self._loading = True
        try:
            self.cats.list.clear()
            for c in self.ctx.checklist.categories():
                self._item(self.cats.list, c.name, c.id)
            self.cats.select(keep_cat)
            self._fill_vendors(keep_ven)
            self._fill_games(keep_game)
        finally:
            self._loading = False

    def _item(self, widget: QListWidget, text: str, ident: int, dim: bool = False) -> None:
        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, ident)
        if dim:
            item.setForeground(Qt.GlobalColor.gray)
        widget.addItem(item)

    def _fill_vendors(self, keep: int | None = None) -> None:
        self.vendors.list.clear()
        cid = self.cats.selected_id()
        if cid is not None:
            for v in self.ctx.storage.games.list_vendors(cid):
                self._item(self.vendors.list, v.name, v.id)
        self.vendors.select(keep)

    def _fill_games(self, keep: int | None = None) -> None:
        self.games.list.clear()
        vid = self.vendors.selected_id()
        if vid is not None:
            for g in self.ctx.storage.games.list_games(vendor_id=vid):
                if g.active or self.show_archived.isChecked():
                    suffix = "" if g.active else "  (archived)"
                    self._item(self.games.list, f"{g.name}  \u2014  resets {g.reset_time:%H:%M}{suffix}", g.id, not g.active)
        self.games.select(keep)

    def _on_cat_changed(self) -> None:
        if not self._loading:
            self._fill_vendors()
            self._fill_games()

    def _on_vendor_changed(self) -> None:
        if not self._loading:
            self._fill_games()

    # ------------------------------------------------------------ actions
    def _done(self, ok: bool) -> None:
        if ok:
            self.changed.emit()

    def _add_cat(self) -> None:
        self._done(dialogs.add_category(self, self.ctx))

    def _rename_cat(self) -> None:
        cid = self.cats.selected_id()
        if cid is not None:
            self._done(dialogs.rename_category(self, self.ctx, cid, self.cats.list.currentItem().text()))

    def _delete_cat(self) -> None:
        cid = self.cats.selected_id()
        if cid is not None and confirm(
            self, "Delete category",
            "Delete this category with all its vendors, games and history?\nThis cannot be undone.",
        ):
            ok, _ = guard(self, self.ctx.checklist.delete_category, cid)
            self._done(ok)

    def _add_vendor(self) -> None:
        self._done(dialogs.add_vendor(self, self.ctx, self.cats.selected_id()))

    def _edit_vendor(self) -> None:
        vid = self.vendors.selected_id()
        if vid is not None:
            self._done(dialogs.edit_vendor(self, self.ctx, vid))

    def _delete_vendor(self) -> None:
        vid = self.vendors.selected_id()
        if vid is not None and confirm(
            self, "Delete vendor",
            "Delete this vendor with all its games and history?\nThis cannot be undone.",
        ):
            ok, _ = guard(self, self.ctx.checklist.delete_vendor, vid)
            self._done(ok)

    def _add_game(self) -> None:
        self._done(dialogs.add_game(self, self.ctx, self.vendors.selected_id()))

    def _edit_game(self) -> None:
        gid = self.games.selected_id()
        if gid is not None:
            self._done(dialogs.edit_game(self, self.ctx, gid))

    def _toggle_archive(self) -> None:
        gid = self.games.selected_id()
        game = self.ctx.storage.games.get_game(gid) if gid is not None else None
        if game is not None:
            ok, _ = guard(self, self.ctx.checklist.set_game_active, gid, not game.active)
            self._done(ok)

    def _delete_game(self) -> None:
        gid = self.games.selected_id()
        if gid is not None and confirm(
            self, "Delete game",
            "Delete this game and its history? This cannot be undone.\n"
            "Tip: Archive hides a game but keeps its history.",
        ):
            ok, _ = guard(self, self.ctx.checklist.delete_game, gid)
            self._done(ok)

    def _move(self, kind: str, column: _Column, delta: int = -1) -> None:
        ident = column.selected_id()
        if ident is not None:
            ok, _ = guard(self, self.ctx.checklist.move, kind, ident, delta)
            self._done(ok)
