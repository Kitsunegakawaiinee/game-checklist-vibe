from datetime import date, time

import pytest

from gamechecklist.domain.errors import NewDayAvailableError
from gamechecklist.domain.models import Source, Status

from .conftest import dt

APR1, APR2, APR3 = date(2026, 4, 1), date(2026, 4, 2), date(2026, 4, 3)


def status(env, game, day=APR1):
    rec = env.storage.day_log.get(day, game.id)
    return rec.status if rec else None


def test_init_sets_sheet_day_from_clock():
    # 03:00 on Apr 2 -> the sheet opens on Apr 1
    from gamechecklist.infra.clock import FakeClock
    from gamechecklist.repository.sqlite_repo import SqliteStorage
    from gamechecklist.services.day_service import DayService
    s = SqliteStorage(":memory:")
    assert DayService(s, FakeClock(dt(4, 2, 3))).ensure_initialized() == APR1


def test_sweep_marks_overdue_pending_as_missed(env):
    a = env.add("A", time(9, 0))    # deadline already passed (clock is 10:00)
    # A was added after its deadline: untracked, so never auto-missed
    assert status(env, a) is None
    assert env.day.sweep() == []

    b = env.add("B", time(16, 0))
    assert status(env, b) is Status.PENDING
    env.clock.set(dt(4, 1, 16, 0))
    assert env.day.sweep() == [b.id]
    rec = env.storage.day_log.get(APR1, b.id)
    assert (rec.status, rec.source) == (Status.MISSED, Source.AUTO)


def test_sweep_leaves_partial_cleared_and_user_pending(env):
    a, b, c = env.add("A"), env.add("B"), env.add("C")
    env.checklist.set_status(a.id, Status.PARTIAL)
    env.checklist.set_status(b.id, Status.CLEARED)
    env.checklist.set_status(c.id, Status.PENDING)   # explicit user choice
    env.clock.set(dt(4, 1, 20))
    assert env.day.sweep() == []
    assert [status(env, g) for g in (a, b, c)] == [Status.PARTIAL, Status.CLEARED, Status.PENDING]


def test_sweep_is_idempotent_and_ignores_archived(env):
    a, b = env.add("A"), env.add("B")
    env.checklist.set_game_active(b.id, False)
    env.clock.set(dt(4, 1, 17))
    assert env.day.sweep() == [a.id]
    assert env.day.sweep() == []
    assert status(env, b) is Status.PENDING


def test_early_morning_game_not_missed_until_its_own_deadline(env):
    g = env.add("Night", time(3, 0))        # deadline Apr 2 03:00, still sheet day Apr 1
    env.clock.set(dt(4, 2, 2, 59))
    assert env.day.sweep() == []
    env.clock.set(dt(4, 2, 3, 0))
    assert env.day.sweep() == [g.id]


def test_next_day_before_cutoff_does_nothing(env):
    env.add("A", time(3, 0))
    env.clock.set(dt(4, 2, 5, 0))
    preview = env.day.preview_next_day()
    assert not preview.available
    result = env.day.next_day()
    assert not result.moved
    assert result.message == "Still Apr 1 until 07:00."
    assert env.storage.state.load().sheet_day == APR1


def test_next_day_closes_old_and_opens_new(env):
    a, b, c = env.add("A"), env.add("B"), env.add("C")
    env.checklist.set_status(a.id, Status.CLEARED)
    env.checklist.set_status(b.id, Status.PARTIAL)
    env.clock.set(dt(4, 2, 7, 5))
    assert env.day.new_day_available()
    preview = env.day.preview_next_day()
    assert preview.available and preview.will_miss == 1 and preview.gap_days == 0
    result = env.day.next_day()
    assert result.moved and result.closed_missed == 1
    assert [status(env, g) for g in (a, b, c)] == [Status.CLEARED, Status.PARTIAL, Status.MISSED]
    assert [status(env, g, APR2) for g in (a, b, c)] == [Status.PENDING] * 3
    assert env.storage.state.load().sheet_day == APR2
    assert not env.day.new_day_available()


def test_next_day_backfills_gap_as_missed(env):
    a = env.add("A")
    env.clock.set(dt(4, 4, 8, 0))          # away: Apr 2 and Apr 3 were skipped
    preview = env.day.preview_next_day()
    assert preview.target_day == date(2026, 4, 4) and preview.gap_days == 2
    env.day.next_day()
    assert [status(env, a, d) for d in (APR1, APR2, APR3)] == [Status.MISSED] * 3
    assert status(env, a, date(2026, 4, 4)) is Status.PENDING


def test_backfill_can_be_disabled(env):
    a = env.add("A")
    env.settings.update(backfill_gaps=False)
    env.clock.set(dt(4, 4, 8, 0))
    env.day.next_day()
    assert status(env, a, APR2) is None and status(env, a, APR3) is None
    assert status(env, a, APR1) is Status.MISSED


def test_reset_today(env):
    a, b = env.add("A"), env.add("B")
    env.checklist.set_status(a.id, Status.CLEARED)
    env.checklist.set_status(b.id, Status.PARTIAL)
    assert env.day.reset_today() == 2
    assert [status(env, g) for g in (a, b)] == [Status.PENDING, Status.PENDING]


def test_reset_today_guard_when_new_day_available(env):
    a = env.add("A")
    env.clock.set(dt(4, 2, 8, 0))
    assert env.day.preview_reset_today().stale
    with pytest.raises(NewDayAvailableError):
        env.day.reset_today()
    env.checklist.set_status(a.id, Status.CLEARED)
    env.day.reset_today(allow_stale=True)        # resets the OLD day on request
    assert status(env, a, APR1) is Status.PENDING
    assert env.storage.state.load().sheet_day == APR1


def test_reset_before_cutoff_uses_previous_day(env):
    a = env.add("A", time(16, 0))
    env.clock.set(dt(4, 2, 3, 0))
    assert not env.day.preview_reset_today().stale
    env.day.reset_today()
    assert status(env, a, APR1) is Status.PENDING
    assert status(env, a, APR2) is None


def test_reset_preview_counts_past_deadline(env):
    env.add("A", time(16, 0))
    env.add("B", time(23, 0))
    env.clock.set(dt(4, 1, 20))
    p = env.day.preview_reset_today()
    assert (p.game_count, p.past_deadline) == (2, 1)
    env.day.reset_today()
    assert len(env.day.sweep()) == 1        # the 16:00 game is missed again right away


def test_new_game_with_future_deadline_is_tracked_immediately(env):
    g = env.add("A", time(23, 0))
    assert status(env, g) is Status.PENDING


def test_restoring_archived_game_tracks_it(env):
    g = env.add("A", time(23, 0))
    env.checklist.set_game_active(g.id, False)
    env.checklist.set_game_active(g.id, True)
    assert status(env, g) is Status.PENDING


def test_dst_reminders_follow_setting(env):
    env.clock.set(dt(11, 1, 12))
    assert [c.region for c in env.day.dst_reminders()] == ["US"]
    env.settings.update(dst_reminder=False)
    assert env.day.dst_reminders() == []
