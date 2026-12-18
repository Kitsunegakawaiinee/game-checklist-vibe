from __future__ import annotations

from collections import defaultdict

from PySide6.QtCore import QSize, QTimer, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout, QHeaderView, QLabel, QMenu, QPushButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..context import AppContext
from ..domain.models import Status
from . import dialogs
from .checkstate import check_state_for, next_status
from .common import guard
from .formatting import status_text, time_left_text
from .widgets.status_button import StatusButton

KEY_ROLE = Qt.ItemDataRole.UserRole
STATUS_ROLE = Qt.ItemDataRole.UserRole + 1   # status shown when the row was built


class ChecklistView(QWidget):
    """Category > Vendor > Game tree. The box cycles not checked -> checked -> partial; the status button sets any status."""

    changed = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._building = False
        self._collapsed: set[tuple[str, int]] = set()

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Game", "Resets (Thai)", "Status", "Time left", "Notes"])
        self.tree.setAlternatingRowColors(True)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(4, 220)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemExpanded.connect(lambda it: self._remember(it, expanded=True))
        self.tree.itemCollapsed.connect(lambda it: self._remember(it, expanded=False))

        bar = QHBoxLayout()
        for text, slot in (
            ("+ Add category", lambda: self._flow(dialogs.add_category)),
            ("+ Add vendor", lambda: self._flow(dialogs.add_vendor)),
            ("+ Add game", lambda: self._flow(dialogs.add_game)),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            bar.addWidget(btn)
        bar.addStretch(1)
        hint = QLabel("Click the box: checked = cleared, half = partial, empty = pending. Status button for Missed.")
        hint.setStyleSheet("color: gray;")
        bar.addWidget(hint)
        for text, slot in (("Expand all", self.tree.expandAll), ("Collapse all", self.tree.collapseAll)):
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            bar.addWidget(btn)

        layout = QVBoxLayout(self)
        layout.addLayout(bar)
        layout.addWidget(self.tree)

    # ------------------------------------------------------------ helpers
    def _emit_changed_later(self) -> None:
        # Deferred: refresh() rebuilds the tree, which must not happen inside
        # a signal handler of one of its own items or widgets.
        QTimer.singleShot(0, self.changed.emit)

    def _flow(self, fn) -> None:
        if fn(self, self.ctx):
            self.changed.emit()

    def _remember(self, item: QTreeWidgetItem, expanded: bool) -> None:
        if self._building:
            return
        key = item.data(0, KEY_ROLE)
        if key:
            (self._collapsed.discard if expanded else self._collapsed.add)(tuple(key))

    # ------------------------------------------------------------ refresh
    def refresh(self) -> None:
        self._building = True
        try:
            self.tree.clear()
            now = self.ctx.clock.now()
            by_vendor = defaultdict(list)
            for row in self.ctx.checklist.board():
                by_vendor[row.vendor.id].append(row)
            vendors = self.ctx.checklist.vendors()
            bold = QFont()
            bold.setBold(True)

            for cat in self.ctx.checklist.categories():
                cat_item = QTreeWidgetItem(self.tree, [cat.name])
                cat_item.setFont(0, bold)
                cat_item.setData(0, KEY_ROLE, ("category", cat.id))
                for vendor in (v for v in vendors if v.category_id == cat.id):
                    ven_item = QTreeWidgetItem(cat_item, [vendor.name])
                    ven_item.setFont(0, bold)
                    ven_item.setData(0, KEY_ROLE, ("vendor", vendor.id))
                    for row in by_vendor.get(vendor.id, []):
                        self._add_game_item(ven_item, row, now)
                    ven_item.setExpanded(("vendor", vendor.id) not in self._collapsed)
                cat_item.setExpanded(("category", cat.id) not in self._collapsed)
        finally:
            self._building = False

    def _add_game_item(self, parent: QTreeWidgetItem, row, now) -> None:
        item = QTreeWidgetItem(parent, [
            row.game.name, f"{row.game.reset_time:%H:%M}", "", time_left_text(row, now), row.game.notes,
        ])
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsUserTristate)
        item.setCheckState(0, check_state_for(row.status))
        item.setData(0, KEY_ROLE, ("game", row.game.id))
        item.setData(0, STATUS_ROLE, row.status)
        item.setSizeHint(0, QSize(0, 30))
        button = StatusButton(row.game.id)
        button.apply(row.display, status_text(row))
        button.statusChosen.connect(self._on_status_chosen)
        self.tree.setItemWidget(item, 2, button)

    # ------------------------------------------------------------- events
    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._building or column != 0:
            return
        key = item.data(0, KEY_ROLE)
        if not key or key[0] != "game":
            return
        # Qt has already advanced the box; decide the new status from what was stored instead,
        # so the cycle is the same on every click: not checked -> checked -> partial -> not checked.
        previous = item.data(0, STATUS_ROLE)
        guard(self, self.ctx.checklist.set_status, key[1], next_status(previous))
        self._emit_changed_later()

    def _on_status_chosen(self, game_id: int, status: Status) -> None:
        guard(self, self.ctx.checklist.set_status, game_id, status)
        self._emit_changed_later()

    def _context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        key = item.data(0, KEY_ROLE) if item else None
        if not key:
            return
        kind, ident = key
        menu = QMenu(self)
        if kind == "game":
            edit = menu.addAction("Edit game\u2026")
            archive = menu.addAction("Archive game (hide, keep history)")
        elif kind == "vendor":
            edit = menu.addAction("Edit vendor\u2026")
            archive = None
        else:
            edit = archive = None
            menu.addAction("Use the Manage tab to edit categories").setEnabled(False)
        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen is edit:
            fn = dialogs.edit_game if kind == "game" else dialogs.edit_vendor
            if fn(self, self.ctx, ident):
                self.changed.emit()
        elif chosen is archive:
            ok, _ = guard(self, self.ctx.checklist.set_game_active, ident, False)
            if ok:
                self.changed.emit()
