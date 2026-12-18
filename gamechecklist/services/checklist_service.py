"""Catalogue CRUD, the daily board and status changes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from ..domain import day_rules
from ..domain.errors import NotFoundError, ValidationError
from ..domain.models import (
    FOCUS_STATUSES, Category, DayRecord, DisplayState, Game, Source, Status, Vendor,
)
from ..infra.clock import Clock
from ..repository.base import Storage
from ._common import current_sheet_day, ensure_row_for_new_game


@dataclass(frozen=True)
class BoardRow:
    game: Game
    vendor: Vendor
    category: Category
    sheet_day: date
    status: Status | None  # None: no record for the day (untracked)
    source: Source | None
    deadline: datetime
    display: DisplayState


def _clean(name: str, what: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValidationError(f"{what} name cannot be empty.")
    return name


class ChecklistService:
    def __init__(self, storage: Storage, clock: Clock):
        self.storage = storage
        self.clock = clock

    # ------------------------------------------------------------ board
    def sheet_day(self) -> date:
        return current_sheet_day(self.storage, self.clock)

    def categories(self) -> list[Category]:
        return self.storage.games.list_categories()

    def vendors(self) -> list[Vendor]:
        return self.storage.games.list_vendors()

    def vendor_choices(self) -> list[tuple[int, str]]:
        cats = {c.id: c for c in self.categories()}
        order = {c.id: i for i, c in enumerate(self.categories())}
        vendors = sorted(self.vendors(), key=lambda v: (order.get(v.category_id, 0), v.sort_order, v.id))
        return [(v.id, f"{cats[v.category_id].name} \u203a {v.name}") for v in vendors]

    def board(self) -> list[BoardRow]:
        state = self.storage.state.load()
        day = state.sheet_day or day_rules.sheet_day(self.clock.now(), state.day_cutoff)
        now = self.clock.now()
        cats = {c.id: c for c in self.storage.games.list_categories()}
        vendors = {v.id: v for v in self.storage.games.list_vendors()}
        records = {r.game_id: r for r in self.storage.day_log.list_for_day(day)}
        rows: list[BoardRow] = []
        for game in self.storage.games.list_games(active_only=True):
            vendor = vendors[game.vendor_id]
            category = cats[vendor.category_id]
            rec = records.get(game.id)
            dl = day_rules.deadline(game.reset_time, day, state.day_cutoff, self.clock.tz)
            status = rec.status if rec else None
            rows.append(BoardRow(
                game, vendor, category, day, status, rec.source if rec else None, dl,
                day_rules.display_state(status, dl, now, state.due_soon_hours),
            ))
        rows.sort(key=lambda r: (
            r.category.sort_order, r.category.id, r.vendor.sort_order, r.vendor.id,
            r.game.sort_order, r.game.id,
        ))
        return rows

    def focus(self) -> list[BoardRow]:
        """What still needs playing: pending only (partial counts as done for now), nearest deadline first."""
        rows = [r for r in self.board() if r.status in FOCUS_STATUSES]
        rows.sort(key=lambda r: (r.deadline, r.game.name.lower()))
        return rows

    # ----------------------------------------------------------- status
    def set_status(
        self, game_id: int, status: Status, day: date | None = None, source: Source = Source.USER
    ) -> DayRecord:
        if self.storage.games.get_game(game_id) is None:
            raise NotFoundError("That game no longer exists.")
        rec = DayRecord(day or self.sheet_day(), game_id, status, source, self.clock.now())
        self.storage.day_log.upsert(rec)
        return rec

    def toggle_cleared(self, game_id: int) -> DayRecord:
        rec = self.storage.day_log.get(self.sheet_day(), game_id)
        target = Status.PENDING if rec and rec.status is Status.CLEARED else Status.CLEARED
        return self.set_status(game_id, target)

    # ------------------------------------------------------- categories
    def add_category(self, name: str) -> Category:
        return self.storage.games.add_category(_clean(name, "Category"))

    def rename_category(self, category_id: int, name: str) -> None:
        cat = self.storage.games.get_category(category_id)
        if cat is None:
            raise NotFoundError("Category no longer exists.")
        cat.name = _clean(name, "Category")
        self.storage.games.update_category(cat)

    def delete_category(self, category_id: int) -> None:
        self.storage.games.delete_category(category_id)

    # ---------------------------------------------------------- vendors
    def add_vendor(self, name: str, category_id: int) -> Vendor:
        if self.storage.games.get_category(category_id) is None:
            raise ValidationError("Pick a category for the vendor.")
        return self.storage.games.add_vendor(_clean(name, "Vendor"), category_id)

    def update_vendor(self, vendor_id: int, name: str | None = None, category_id: int | None = None) -> None:
        vendor = self.storage.games.get_vendor(vendor_id)
        if vendor is None:
            raise NotFoundError("Vendor no longer exists.")
        if name is not None:
            vendor.name = _clean(name, "Vendor")
        if category_id is not None:
            if self.storage.games.get_category(category_id) is None:
                raise ValidationError("Pick a category for the vendor.")
            vendor.category_id = category_id
        self.storage.games.update_vendor(vendor)

    def delete_vendor(self, vendor_id: int) -> None:
        self.storage.games.delete_vendor(vendor_id)

    # ------------------------------------------------------------ games
    def add_game(self, name: str, vendor_id: int, reset_time: time, notes: str = "") -> Game:
        if self.storage.games.get_vendor(vendor_id) is None:
            raise ValidationError("Pick a vendor for the game.")
        with self.storage.transaction():
            game = self.storage.games.add_game(
                Game(None, _clean(name, "Game"), vendor_id, reset_time, True, 0, notes.strip())
            )
            ensure_row_for_new_game(self.storage, self.clock, game)
        return game

    def update_game(
        self, game_id: int, *, name: str | None = None, vendor_id: int | None = None,
        reset_time: time | None = None, notes: str | None = None,
    ) -> Game:
        game = self.storage.games.get_game(game_id)
        if game is None:
            raise NotFoundError("That game no longer exists.")
        if name is not None:
            game.name = _clean(name, "Game")
        if vendor_id is not None:
            if self.storage.games.get_vendor(vendor_id) is None:
                raise ValidationError("Pick a vendor for the game.")
            game.vendor_id = vendor_id
        if reset_time is not None:
            game.reset_time = reset_time
        if notes is not None:
            game.notes = notes.strip()
        self.storage.games.update_game(game)
        return game

    def set_game_active(self, game_id: int, active: bool) -> None:
        game = self.storage.games.get_game(game_id)
        if game is None:
            raise NotFoundError("That game no longer exists.")
        with self.storage.transaction():
            game.active = active
            self.storage.games.update_game(game)
            if active:
                ensure_row_for_new_game(self.storage, self.clock, game)

    def delete_game(self, game_id: int) -> None:
        self.storage.games.delete_game(game_id)

    # --------------------------------------------------------- ordering
    def move(self, kind: str, item_id: int, delta: int) -> None:
        """Move a category/vendor/game up (-1) or down (+1) among its siblings."""
        repo = self.storage.games
        if kind == "category":
            items, save = repo.list_categories(), repo.update_category
        elif kind == "vendor":
            vendor = repo.get_vendor(item_id)
            if vendor is None:
                raise NotFoundError("Vendor no longer exists.")
            items, save = repo.list_vendors(vendor.category_id), repo.update_vendor
        elif kind == "game":
            game = repo.get_game(item_id)
            if game is None:
                raise NotFoundError("That game no longer exists.")
            items, save = repo.list_games(vendor_id=game.vendor_id), repo.update_game
        else:
            raise ValueError(f"Unknown kind {kind!r}")
        ids = [i.id for i in items]
        idx = ids.index(item_id)
        new = idx + delta
        if not 0 <= new < len(items):
            return
        items[idx], items[new] = items[new], items[idx]
        with self.storage.transaction():
            for order, item in enumerate(items):
                item.sort_order = order
                save(item)
