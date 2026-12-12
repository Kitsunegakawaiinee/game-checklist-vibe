import sqlite3
from datetime import date, time

import pytest

from gamechecklist.domain.errors import DuplicateNameError, NotFoundError
from gamechecklist.domain.models import DayRecord, Game, Source, Status
from gamechecklist.repository.sqlite_repo import SqliteStorage

from .conftest import dt


@pytest.fixture
def st():
    s = SqliteStorage(":memory:")
    yield s
    s.close()


def test_catalogue_crud_and_order(st):
    g = st.games
    c1, c2 = g.add_category("H game"), g.add_category("game")
    assert [c.name for c in g.list_categories()] == ["H game", "game"]
    assert (c1.sort_order, c2.sort_order) == (0, 1)
    v = g.add_vendor("Nutaku", c1.id)
    game = g.add_game(Game(None, "Project QT", v.id, time(16, 0)))
    assert g.get_game(game.id).reset_time == time(16, 0)
    game.name, game.reset_time = "QT", time(3, 5)
    g.update_game(game)
    assert g.get_game(game.id).name == "QT" and g.get_game(game.id).reset_time == time(3, 5)
    assert [x.id for x in g.list_games(active_only=True)] == [game.id]
    game.active = False
    g.update_game(game)
    assert g.list_games(active_only=True) == [] and len(g.list_games()) == 1


def test_unique_names_case_insensitive(st):
    st.games.add_category("Nutaku")
    with pytest.raises(DuplicateNameError):
        st.games.add_category("nutaku")


def test_update_missing_raises(st):
    with pytest.raises(NotFoundError):
        st.games.update_game(Game(999, "x", 1, time(1, 0)))


def test_cascade_delete(st):
    c = st.games.add_category("c")
    v = st.games.add_vendor("v", c.id)
    g = st.games.add_game(Game(None, "g", v.id, time(1, 0)))
    st.day_log.upsert(DayRecord(date(2026, 4, 1), g.id, Status.CLEARED, Source.USER, dt(4, 1, 10)))
    st.games.delete_category(c.id)
    assert st.games.list_vendors() == [] and st.games.list_games() == []
    assert st.day_log.list_range() == []


def test_day_log_upsert_and_ranges(st):
    c = st.games.add_category("c")
    v = st.games.add_vendor("v", c.id)
    g = st.games.add_game(Game(None, "g", v.id, time(1, 0)))
    d1, d2, d3 = date(2026, 4, 1), date(2026, 4, 2), date(2026, 4, 3)
    st.day_log.upsert_many([DayRecord(d, g.id, Status.PENDING, Source.AUTO, dt(4, 1, 10)) for d in (d1, d2, d3)])
    st.day_log.upsert(DayRecord(d2, g.id, Status.CLEARED, Source.USER, dt(4, 2, 10)))
    assert st.day_log.get(d2, g.id).status is Status.CLEARED
    assert st.day_log.get(d2, g.id).source is Source.USER
    assert len(st.day_log.list_for_day(d2)) == 1
    assert [r.sheet_day for r in st.day_log.list_for_game(g.id, d2, d3)] == [d2, d3]
    assert [r.sheet_day for r in st.day_log.list_range(end=d1)] == [d1]
    assert st.day_log.get(d1, 999) is None


def test_invalid_status_rejected(st):
    c = st.games.add_category("c")
    v = st.games.add_vendor("v", c.id)
    g = st.games.add_game(Game(None, "g", v.id, time(1, 0)))
    with pytest.raises(sqlite3.IntegrityError):
        st._db.execute(
            "INSERT INTO day_log VALUES ('2026-04-01', ?, 'bogus', 'user', 'x')", (g.id,)
        )


def test_state_roundtrip(st):
    s = st.state.load()
    assert s.sheet_day is None and s.day_cutoff == time(7, 0) and s.base_tz == "Asia/Bangkok"
    s.sheet_day, s.day_cutoff, s.backfill_gaps = date(2026, 4, 1), time(6, 30), False
    st.state.save(s)
    s2 = st.state.load()
    assert (s2.sheet_day, s2.day_cutoff, s2.backfill_gaps) == (date(2026, 4, 1), time(6, 30), False)


def test_transaction_rolls_back(st):
    with pytest.raises(RuntimeError):
        with st.transaction():
            st.games.add_category("temp")
            raise RuntimeError("boom")
    assert st.games.list_categories() == []


def test_nested_transaction_commits_once(st):
    with st.transaction():
        with st.transaction():
            st.games.add_category("a")
        st.games.add_category("b")
    assert len(st.games.list_categories()) == 2


def test_persists_to_file(tmp_path):
    path = tmp_path / "sub" / "db.sqlite"
    s = SqliteStorage(path)
    s.games.add_category("kept")
    s.close()
    s2 = SqliteStorage(path)
    assert [c.name for c in s2.games.list_categories()] == ["kept"]
    s2.close()
