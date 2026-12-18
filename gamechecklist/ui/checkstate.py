"""Mapping between a game's Status and a tri-state check box."""
from __future__ import annotations

from PySide6.QtCore import Qt

from ..domain.models import Status

_TO_CHECK = {
    Status.CLEARED: Qt.CheckState.Checked,
    Status.PARTIAL: Qt.CheckState.PartiallyChecked,
}

# One click: not checked -> checked -> partial -> not checked.
# (Checking is the common action, so it is a single click from "not checked".)
_NEXT = {
    Status.PENDING: Status.CLEARED,
    Status.MISSED: Status.CLEARED,
    Status.CLEARED: Status.PARTIAL,
    Status.PARTIAL: Status.PENDING,
}


def check_state_for(status: Status | None) -> Qt.CheckState:
    return _TO_CHECK.get(status, Qt.CheckState.Unchecked)


def next_status(status: Status | None) -> Status:
    return _NEXT.get(status, Status.CLEARED)
