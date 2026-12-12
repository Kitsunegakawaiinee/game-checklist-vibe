from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QMenu, QToolButton

from ...domain.models import DisplayState, Status
from ..theme import DISPLAY_COLORS


class StatusButton(QToolButton):
    """Shows a game's state; click to pick another status from a menu."""

    statusChosen = Signal(int, object)  # game_id, Status

    def __init__(self, game_id: int, parent=None):
        super().__init__(parent)
        self.game_id = game_id
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setMinimumWidth(130)
        self.setMinimumHeight(24)
        menu = QMenu(self)
        for status in Status:
            action = menu.addAction(status.label)
            action.triggered.connect(lambda _checked=False, s=status: self.statusChosen.emit(self.game_id, s))
        self.setMenu(menu)

    def apply(self, display: DisplayState, text: str) -> None:
        bg, fg = DISPLAY_COLORS[display]
        self.setText(text)
        self.setStyleSheet(
            f"QToolButton {{ background:{bg}; color:{fg}; border:1px solid {fg}55; "
            f"border-radius:4px; padding:2px 8px; }}"
            "QToolButton::menu-indicator { image: none; }"
        )
