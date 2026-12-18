"""Headless smoke tests: build the real window against an in-memory database."""
from __future__ import annotations

import os
from datetime import date, time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from gamechecklist.context import build_context  # noqa: E402
from gamechecklist.domain.models import Status  # noqa: E402
from gamechecklist.infra.clock import FakeClock  # noqa: E402
from gamechecklist.ui import main_window as mw  # noqa: E402
from gamechecklist.ui.main_window import MainWindow  # noqa: E402

from .conftest import dt  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp):
    clock = FakeClock(dt(4, 1, 10))
    ctx = build_context(":memory:", clock=clock)
    cat = ctx.checklist.add_category("H game")
    nutaku = ctx.checklist.add_vendor("Nutaku", cat.id)
    ctx.checklist.add_vendor("Empty vendor", cat.id)
    ctx.checklist.add_game("Project QT", nutaku.id, time(16, 0))
    ctx.checklist.add_game("M:brace", nutaku.id, time(23, 0))
    win = MainWindow(ctx)
    yield win
    win.scheduler.stop()
    win.close()


def game_items(tree):
    out = []
    def walk(item):
        key = item.data(0, Qt.ItemDataRole.UserRole)
        if key and key[0] == "game":
            out.append(item)
        for i in range(item.childCount()):
            walk(item.child(i))
    for i in range(tree.topLevelItemCount()):
        walk(tree.topLevelItem(i))
    return out


def test_header_and_tree(window):
    assert "2026-04-01" in window.day_label.text()
    assert len(game_items(window.checklist_view.tree)) == 2
    # empty vendors are still visible so a new vendor does not "disappear"
    cat_item = window.checklist_view.tree.topLevelItem(0)
    assert cat_item.childCount() == 2


def test_ticking_checkbox_clears_game(window):
    item = game_items(window.checklist_view.tree)[0]
    item.setCheckState(0, Qt.CheckState.Checked)
    game_id = item.data(0, Qt.ItemDataRole.UserRole)[1]
    assert window.ctx.storage.day_log.get(date(2026, 4, 1), game_id).status is Status.CLEARED
    qapp = QApplication.instance()
    qapp.processEvents()            # deferred refresh
    assert window.progress.text() == "1/2 cleared"


def test_checkbox_cycles_checked_partial_pending(window):
    qapp = QApplication.instance()
    tree = window.checklist_view.tree
    game_id = game_items(tree)[0].data(0, Qt.ItemDataRole.UserRole)[1]
    seen = []
    for _ in range(3):
        item = next(i for i in game_items(tree) if i.data(0, Qt.ItemDataRole.UserRole)[1] == game_id)
        item.setCheckState(0, Qt.CheckState.Checked if item.checkState(0) != Qt.CheckState.Checked
                           else Qt.CheckState.PartiallyChecked)   # any change = one click
        seen.append(window.ctx.storage.day_log.get(date(2026, 4, 1), game_id).status)
        qapp.processEvents()
    assert seen == [Status.CLEARED, Status.PARTIAL, Status.PENDING]
    item = next(i for i in game_items(tree) if i.data(0, Qt.ItemDataRole.UserRole)[1] == game_id)
    assert item.checkState(0) == Qt.CheckState.Unchecked


def test_tick_marks_overdue_missed_and_updates_ui(window):
    window.ctx.clock.set(dt(4, 1, 16, 5))
    window.on_tick()
    texts = {i.text(0): window.checklist_view.tree.itemWidget(i, 2).text()
             for i in game_items(window.checklist_view.tree)}
    assert texts["Project QT"] == "Missed (auto)"
    assert texts["M:brace"] in ("Pending", "Due soon")


def test_focus_view_excludes_done(window):
    first = window.ctx.checklist.board()[0].game
    window.ctx.checklist.set_status(first.id, Status.CLEARED)
    window.focus_view.refresh()
    assert window.focus_view.table.rowCount() == 1
    assert window.focus_view.table.item(0, 1).text() == "M:brace"
    headers = [window.focus_view.table.horizontalHeaderItem(c).text() for c in range(5)]
    assert "Vendor" not in headers


def test_focus_check_block_sets_status(window):
    from gamechecklist.ui.widgets.check_block import CheckBlock
    fv = window.focus_view
    fv.refresh()
    block = fv.table.cellWidget(0, 0)
    assert isinstance(block, CheckBlock)
    game_id = block.game_id
    block.statusChosen.emit(game_id, Status.PARTIAL)
    assert window.ctx.storage.day_log.get(date(2026, 4, 1), game_id).status is Status.PARTIAL
    QApplication.instance().processEvents()
    fv.refresh()   # only the visible tab refreshes on its own
    assert all(fv.table.cellWidget(r, 0).game_id != game_id for r in range(fv.table.rowCount()))


def test_next_day_flow(window, monkeypatch):
    monkeypatch.setattr(mw, "confirm", lambda *a, **k: True)
    infos = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: infos.append(a[2]))

    window.ctx.clock.set(dt(4, 2, 5, 0))
    window.next_btn.click()
    assert infos == ["Still Apr 1 until 07:00."]
    assert window.ctx.checklist.sheet_day() == date(2026, 4, 1)

    window.ctx.clock.set(dt(4, 2, 7, 30))
    window.refresh_all()
    assert window.new_day_banner.isVisible() or not window.new_day_banner.isHidden()
    window.next_btn.click()
    assert window.ctx.checklist.sheet_day() == date(2026, 4, 2)
    assert "2026-04-02" in window.day_label.text()
    assert window.new_day_banner.isHidden()


def test_reset_today_flow(window, monkeypatch):
    monkeypatch.setattr(mw, "confirm", lambda *a, **k: True)
    for row in window.ctx.checklist.board():
        window.ctx.checklist.set_status(row.game.id, Status.CLEARED)
    window.reset_btn.click()
    assert {r.status for r in window.ctx.checklist.board()} == {Status.PENDING}


def test_dashboard_and_manage_render(window):
    window.tabs.setCurrentWidget(window.dashboard_view)
    window.ctx.clock.set(dt(4, 1, 17))
    window.on_tick()
    dash = window.dashboard_view
    assert dash.progress.text() == "0/2 cleared"
    assert dash.missing.rowCount() == 1 and dash.missing.item(0, 0).text() == "Project QT"
    assert dash.heatmap.rowCount() == 2 and dash.heatmap.columnCount() == 14

    window.tabs.setCurrentWidget(window.manage_view)
    manage = window.manage_view
    assert manage.cats.list.count() == 1
    assert manage.vendors.list.count() == 2
    assert manage.games.list.count() in (0, 2)     # depends on which vendor is selected first


def test_heatmap_edit_updates_history(window):
    from datetime import timedelta
    game = window.ctx.checklist.board()[0].game
    day = date(2026, 3, 30)
    window.dashboard_view._on_heatmap_edit(game.id, day, Status.MISSED)
    assert window.ctx.storage.day_log.get(day, game.id).status is Status.MISSED


def test_dst_banner_only_in_window(window):
    # Apr 1 is 3 days after the EU change (Mar 29), so the banner is up at first
    assert not window.dst_banner.isHidden()
    window.ctx.clock.set(dt(12, 5, 12))
    window.refresh_all()
    assert window.dst_banner.isHidden()
    window.ctx.clock.set(dt(11, 1, 12))
    window.refresh_all()
    assert not window.dst_banner.isHidden()
    window._dismiss_dst()
    window.refresh_all()
    assert window.dst_banner.isHidden()
