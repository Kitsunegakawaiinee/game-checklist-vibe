from datetime import time

import pytest

from gamechecklist.domain.errors import DuplicateNameError, NotFoundError, ValidationError
from gamechecklist.domain.models import DisplayState, Source, Status

from .conftest import dt


def test_board_order_and_display(env):
    cs = env.checklist
    c = cs.add_category("H game")
    n = cs.add_vendor("Nutaku", c.id)
    e = cs.add_vendor("Ero lab", c.id)
    cs.add_game("Zeta", e.id, time(23, 0))
    cs.add_game("Alpha", n.id, time(11, 0))     # due within 2h of 10:00
    cs.add_game("Beta", n.id, time(22, 0))
    rows = cs.board()
    assert [r.game.name for r in rows] == ["Alpha", "Beta", "Zeta"]   # vendor order, then game order
    assert [r.display for r in rows] == [DisplayState.DUE_SOON, DisplayState.PENDING, DisplayState.PENDING]


def test_focus_sorted_by_deadline_and_excludes_done(env):
    a = env.add("A", time(22, 0))
    b = env.add("B", time(12, 0))
    c = env.add("C", time(18, 0))
    d = env.add("D", time(20, 0))
    env.checklist.set_status(c.id, Status.CLEARED)
    env.checklist.set_status(d.id, Status.PARTIAL)
    assert [r.game.name for r in env.checklist.focus()] == ["B", "A"]   # partial and cleared are done for focus
    env.checklist.set_status(b.id, Status.MISSED)
    assert "B" not in [r.game.name for r in env.checklist.focus()]


def test_toggle_cleared(env):
    g = env.add()
    assert env.checklist.toggle_cleared(g.id).status is Status.CLEARED
    rec = env.checklist.toggle_cleared(g.id)
    assert (rec.status, rec.source) == (Status.PENDING, Source.USER)


def test_edit_a_past_day(env):
    from datetime import date
    g = env.add()
    env.checklist.set_status(g.id, Status.MISSED, day=date(2026, 3, 30))
    assert env.storage.day_log.get(date(2026, 3, 30), g.id).status is Status.MISSED


def test_validation_and_duplicates(env):
    with pytest.raises(ValidationError):
        env.checklist.add_category("   ")
    cat = env.checklist.add_category("A")
    with pytest.raises(DuplicateNameError):
        env.checklist.add_category("a")
    with pytest.raises(ValidationError):
        env.checklist.add_vendor("V", 999)
    v = env.checklist.add_vendor("V", cat.id)
    env.checklist.add_game("G", v.id, time(1, 0))
    with pytest.raises(DuplicateNameError):
        env.checklist.add_game("g", v.id, time(2, 0))
    with pytest.raises(ValidationError):
        env.checklist.add_game("X", 999, time(1, 0))
    with pytest.raises(NotFoundError):
        env.checklist.set_status(12345, Status.CLEARED)


def test_update_game_and_archive(env):
    g = env.add("Old", time(16, 0))
    env.checklist.update_game(g.id, name="New", reset_time=time(5, 0), notes=" US server ")
    got = env.storage.games.get_game(g.id)
    assert (got.name, got.reset_time, got.notes) == ("New", time(5, 0), "US server")
    env.checklist.set_game_active(g.id, False)
    assert env.checklist.board() == []
    assert len(env.storage.games.list_games()) == 1      # history preserved


def test_move_reorders_siblings(env):
    v = env.add("A").vendor_id
    b = env.checklist.add_game("B", v, time(1, 0))
    env.checklist.add_game("C", v, time(1, 0))
    env.checklist.move("game", b.id, -1)
    assert [g.name for g in env.storage.games.list_games()] == ["B", "A", "C"]
    env.checklist.move("game", b.id, -1)                  # already first: no-op
    assert [g.name for g in env.storage.games.list_games()] == ["B", "A", "C"]
    env.checklist.move("game", b.id, +1)
    assert [g.name for g in env.storage.games.list_games()] == ["A", "B", "C"]


def test_vendor_choices(env):
    c = env.checklist.add_category("H game")
    v = env.checklist.add_vendor("Nutaku", c.id)
    assert env.checklist.vendor_choices() == [(v.id, "H game \u203a Nutaku")]
