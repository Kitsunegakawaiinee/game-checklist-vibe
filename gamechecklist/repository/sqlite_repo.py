"""SQLite implementation of the storage interfaces.

Autosave: the connection runs in autocommit mode, so every single write is
committed immediately. Multi-step operations use ``transaction()``.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, time
from pathlib import Path

from ..domain.errors import DuplicateNameError, NotFoundError
from ..domain.models import (
    AppState, Category, DayRecord, Game, Source, Status, Vendor,
)
from .base import DayLogRepo, GameRepo, StateRepo, Storage

# Each migration is a list of statements; index + 1 == schema version.
MIGRATIONS: list[list[str]] = [
    [
        """CREATE TABLE category (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE COLLATE NOCASE,
            sort_order INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE vendor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL COLLATE NOCASE,
            category_id INTEGER NOT NULL REFERENCES category(id) ON DELETE CASCADE,
            sort_order INTEGER NOT NULL DEFAULT 0,
            UNIQUE (category_id, name))""",
        """CREATE TABLE game (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL COLLATE NOCASE,
            vendor_id INTEGER NOT NULL REFERENCES vendor(id) ON DELETE CASCADE,
            reset_time TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0,
            notes TEXT NOT NULL DEFAULT '',
            recurrence TEXT NOT NULL DEFAULT 'daily',
            UNIQUE (vendor_id, name))""",
        """CREATE TABLE day_log (
            sheet_day TEXT NOT NULL,
            game_id INTEGER NOT NULL REFERENCES game(id) ON DELETE CASCADE,
            status TEXT NOT NULL CHECK (status IN ('pending','cleared','partial','missed')),
            source TEXT NOT NULL CHECK (source IN ('user','auto')),
            updated_at TEXT NOT NULL,
            PRIMARY KEY (sheet_day, game_id))""",
        "CREATE INDEX idx_day_log_game_day ON day_log (game_id, sheet_day)",
        "CREATE TABLE app_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    ],
]


class _Db:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
            self.conn.execute("PRAGMA synchronous = NORMAL")
        self._lock = threading.RLock()
        self._depth = 0
        self._migrate()

    def _migrate(self) -> None:
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        for number, statements in enumerate(MIGRATIONS[version:], start=version + 1):
            with self.transaction():
                for stmt in statements:
                    self.conn.execute(stmt)
                self.conn.execute(f"PRAGMA user_version = {number}")

    @contextmanager
    def transaction(self):
        with self._lock:
            outermost = self._depth == 0
            if outermost:
                self.conn.execute("BEGIN")
            self._depth += 1
            try:
                yield
            except BaseException:
                self._depth -= 1
                if outermost:
                    self.conn.execute("ROLLBACK")
                raise
            else:
                self._depth -= 1
                if outermost:
                    self.conn.execute("COMMIT")

    def execute(self, sql: str, params=()) -> sqlite3.Cursor:
        try:
            with self._lock:
                return self.conn.execute(sql, params)
        except sqlite3.IntegrityError as exc:
            if "UNIQUE" in str(exc):
                raise DuplicateNameError("That name already exists here.") from exc
            raise

    def executemany(self, sql: str, rows) -> None:
        with self._lock:
            self.conn.executemany(sql, rows)

    def close(self) -> None:
        self.conn.close()


def _time_str(t: time) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


class SqliteGameRepo(GameRepo):
    def __init__(self, db: _Db):
        self._db = db

    def _next_order(self, table: str, where: str = "1=1", params=()) -> int:
        row = self._db.execute(
            f"SELECT COALESCE(MAX(sort_order), -1) + 1 FROM {table} WHERE {where}", params
        ).fetchone()
        return row[0]

    @staticmethod
    def _check(cur: sqlite3.Cursor, what: str) -> None:
        if cur.rowcount == 0:
            raise NotFoundError(f"{what} no longer exists.")

    # categories
    def list_categories(self) -> list[Category]:
        rows = self._db.execute("SELECT * FROM category ORDER BY sort_order, id").fetchall()
        return [Category(r["id"], r["name"], r["sort_order"]) for r in rows]

    def get_category(self, category_id: int) -> Category | None:
        r = self._db.execute("SELECT * FROM category WHERE id = ?", (category_id,)).fetchone()
        return Category(r["id"], r["name"], r["sort_order"]) if r else None

    def add_category(self, name: str) -> Category:
        order = self._next_order("category")
        cur = self._db.execute("INSERT INTO category (name, sort_order) VALUES (?, ?)", (name, order))
        return Category(cur.lastrowid, name, order)

    def update_category(self, category: Category) -> None:
        cur = self._db.execute(
            "UPDATE category SET name = ?, sort_order = ? WHERE id = ?",
            (category.name, category.sort_order, category.id),
        )
        self._check(cur, "Category")

    def delete_category(self, category_id: int) -> None:
        self._db.execute("DELETE FROM category WHERE id = ?", (category_id,))

    # vendors
    @staticmethod
    def _vendor(r) -> Vendor:
        return Vendor(r["id"], r["name"], r["category_id"], r["sort_order"])

    def list_vendors(self, category_id: int | None = None) -> list[Vendor]:
        if category_id is None:
            rows = self._db.execute("SELECT * FROM vendor ORDER BY sort_order, id").fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM vendor WHERE category_id = ? ORDER BY sort_order, id", (category_id,)
            ).fetchall()
        return [self._vendor(r) for r in rows]

    def get_vendor(self, vendor_id: int) -> Vendor | None:
        r = self._db.execute("SELECT * FROM vendor WHERE id = ?", (vendor_id,)).fetchone()
        return self._vendor(r) if r else None

    def add_vendor(self, name: str, category_id: int) -> Vendor:
        order = self._next_order("vendor", "category_id = ?", (category_id,))
        cur = self._db.execute(
            "INSERT INTO vendor (name, category_id, sort_order) VALUES (?, ?, ?)",
            (name, category_id, order),
        )
        return Vendor(cur.lastrowid, name, category_id, order)

    def update_vendor(self, vendor: Vendor) -> None:
        cur = self._db.execute(
            "UPDATE vendor SET name = ?, category_id = ?, sort_order = ? WHERE id = ?",
            (vendor.name, vendor.category_id, vendor.sort_order, vendor.id),
        )
        self._check(cur, "Vendor")

    def delete_vendor(self, vendor_id: int) -> None:
        self._db.execute("DELETE FROM vendor WHERE id = ?", (vendor_id,))

    # games
    @staticmethod
    def _game(r) -> Game:
        return Game(
            id=r["id"], name=r["name"], vendor_id=r["vendor_id"],
            reset_time=time.fromisoformat(r["reset_time"]), active=bool(r["active"]),
            sort_order=r["sort_order"], notes=r["notes"], recurrence=r["recurrence"],
        )

    def list_games(self, active_only: bool = False, vendor_id: int | None = None) -> list[Game]:
        clauses, params = [], []
        if active_only:
            clauses.append("active = 1")
        if vendor_id is not None:
            clauses.append("vendor_id = ?")
            params.append(vendor_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._db.execute(f"SELECT * FROM game {where} ORDER BY sort_order, id", params).fetchall()
        return [self._game(r) for r in rows]

    def get_game(self, game_id: int) -> Game | None:
        r = self._db.execute("SELECT * FROM game WHERE id = ?", (game_id,)).fetchone()
        return self._game(r) if r else None

    def add_game(self, game: Game) -> Game:
        order = self._next_order("game", "vendor_id = ?", (game.vendor_id,))
        cur = self._db.execute(
            """INSERT INTO game (name, vendor_id, reset_time, active, sort_order, notes, recurrence)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (game.name, game.vendor_id, _time_str(game.reset_time), int(game.active),
             order, game.notes, game.recurrence),
        )
        return Game(cur.lastrowid, game.name, game.vendor_id, game.reset_time,
                    game.active, order, game.notes, game.recurrence)

    def update_game(self, game: Game) -> None:
        cur = self._db.execute(
            """UPDATE game SET name = ?, vendor_id = ?, reset_time = ?, active = ?,
               sort_order = ?, notes = ?, recurrence = ? WHERE id = ?""",
            (game.name, game.vendor_id, _time_str(game.reset_time), int(game.active),
             game.sort_order, game.notes, game.recurrence, game.id),
        )
        self._check(cur, "Game")

    def delete_game(self, game_id: int) -> None:
        self._db.execute("DELETE FROM game WHERE id = ?", (game_id,))


class SqliteDayLogRepo(DayLogRepo):
    _UPSERT = """INSERT INTO day_log (sheet_day, game_id, status, source, updated_at)
                 VALUES (?, ?, ?, ?, ?)
                 ON CONFLICT (sheet_day, game_id) DO UPDATE SET
                   status = excluded.status, source = excluded.source,
                   updated_at = excluded.updated_at"""

    def __init__(self, db: _Db):
        self._db = db

    @staticmethod
    def _record(r) -> DayRecord:
        return DayRecord(
            date.fromisoformat(r["sheet_day"]), r["game_id"], Status(r["status"]),
            Source(r["source"]), datetime.fromisoformat(r["updated_at"]),
        )

    @staticmethod
    def _row(rec: DayRecord) -> tuple:
        return (rec.sheet_day.isoformat(), rec.game_id, rec.status.value,
                rec.source.value, rec.updated_at.isoformat())

    def get(self, day: date, game_id: int) -> DayRecord | None:
        r = self._db.execute(
            "SELECT * FROM day_log WHERE sheet_day = ? AND game_id = ?", (day.isoformat(), game_id)
        ).fetchone()
        return self._record(r) if r else None

    def upsert(self, record: DayRecord) -> None:
        self._db.execute(self._UPSERT, self._row(record))

    def upsert_many(self, records: list[DayRecord]) -> None:
        if records:
            self._db.executemany(self._UPSERT, [self._row(r) for r in records])

    def list_for_day(self, day: date) -> list[DayRecord]:
        rows = self._db.execute("SELECT * FROM day_log WHERE sheet_day = ?", (day.isoformat(),)).fetchall()
        return [self._record(r) for r in rows]

    def _range(self, extra: str, params: list, start: date | None, end: date | None) -> list[DayRecord]:
        clauses = [extra] if extra else []
        if start is not None:
            clauses.append("sheet_day >= ?")
            params.append(start.isoformat())
        if end is not None:
            clauses.append("sheet_day <= ?")
            params.append(end.isoformat())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._db.execute(
            f"SELECT * FROM day_log {where} ORDER BY sheet_day, game_id", params
        ).fetchall()
        return [self._record(r) for r in rows]

    def list_for_game(self, game_id: int, start: date | None = None, end: date | None = None) -> list[DayRecord]:
        return self._range("game_id = ?", [game_id], start, end)

    def list_range(self, start: date | None = None, end: date | None = None) -> list[DayRecord]:
        return self._range("", [], start, end)


class SqliteStateRepo(StateRepo):
    def __init__(self, db: _Db):
        self._db = db

    def load(self) -> AppState:
        raw = {r["key"]: r["value"] for r in self._db.execute("SELECT key, value FROM app_state")}
        s = AppState()
        if "sheet_day" in raw:
            s.sheet_day = date.fromisoformat(raw["sheet_day"])
        if "day_cutoff" in raw:
            s.day_cutoff = time.fromisoformat(raw["day_cutoff"])
        s.base_tz = raw.get("base_tz", s.base_tz)
        s.backfill_gaps = raw.get("backfill_gaps", "1") == "1"
        s.dst_reminder = raw.get("dst_reminder", "1") == "1"
        s.sweep_interval_seconds = int(raw.get("sweep_interval_seconds", s.sweep_interval_seconds))
        s.due_soon_hours = int(raw.get("due_soon_hours", s.due_soon_hours))
        return s

    def save(self, state: AppState) -> None:
        items = {
            "day_cutoff": _time_str(state.day_cutoff),
            "base_tz": state.base_tz,
            "backfill_gaps": "1" if state.backfill_gaps else "0",
            "dst_reminder": "1" if state.dst_reminder else "0",
            "sweep_interval_seconds": str(state.sweep_interval_seconds),
            "due_soon_hours": str(state.due_soon_hours),
        }
        if state.sheet_day is not None:
            items["sheet_day"] = state.sheet_day.isoformat()
        with self._db.transaction():
            for key, value in items.items():
                self._db.execute(
                    "INSERT INTO app_state (key, value) VALUES (?, ?) "
                    "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )


class SqliteStorage(Storage):
    def __init__(self, path: str | Path = ":memory:"):
        self._db = _Db(str(path))
        self._games = SqliteGameRepo(self._db)
        self._day_log = SqliteDayLogRepo(self._db)
        self._state = SqliteStateRepo(self._db)

    @property
    def games(self) -> GameRepo:
        return self._games

    @property
    def day_log(self) -> DayLogRepo:
        return self._day_log

    @property
    def state(self) -> StateRepo:
        return self._state

    def transaction(self):
        return self._db.transaction()

    def close(self) -> None:
        self._db.close()
