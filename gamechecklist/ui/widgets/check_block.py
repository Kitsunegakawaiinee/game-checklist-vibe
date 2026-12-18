from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget

from ...domain.models import Status

# (status, symbol, tooltip) in display order: not checked / partial / checked
_CHOICES = (
    (Status.PENDING, "\u2610", "Not checked (pending)"),
    (Status.PARTIAL, "\u25d0", "Partial"),
    (Status.CLEARED, "\u2611", "Checked (cleared)"),
)


class CheckBlock(QWidget):
    """Three small buttons: not checked / partial / checked. One click sets the status."""

    statusChosen = Signal(int, object)  # game_id, Status

    def __init__(self, game_id: int, current: Status | None, parent=None):
        super().__init__(parent)
        self.game_id = game_id
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(2)
        for status, symbol, tip in _CHOICES:
            btn = QToolButton()
            btn.setText(symbol)
            btn.setToolTip(tip)
            btn.setCheckable(True)
            btn.setChecked(status is current)
            btn.setMinimumSize(26, 24)
            btn.clicked.connect(lambda _c=False, s=status: self.statusChosen.emit(self.game_id, s))
            layout.addWidget(btn)
