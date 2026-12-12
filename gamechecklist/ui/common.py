from __future__ import annotations

from typing import Any, Callable

from PySide6.QtWidgets import QMessageBox

from ..domain.errors import AppError


def guard(parent, fn: Callable[..., Any], *args, **kwargs) -> tuple[bool, Any]:
    """Run a service call; show user-facing errors in a dialog instead of crashing."""
    try:
        return True, fn(*args, **kwargs)
    except AppError as exc:
        QMessageBox.warning(parent, "Cannot do that", str(exc))
        return False, None


def confirm(parent, title: str, text: str) -> bool:
    answer = QMessageBox.question(parent, title, text)
    return answer == QMessageBox.StandardButton.Yes
