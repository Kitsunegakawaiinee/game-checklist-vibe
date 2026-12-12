from datetime import date, time, timedelta

from gamechecklist.domain.models import DayRecord, Source, Status

from .conftest import dt

APR1 = date(2026, 4, 1)


def put(env, game, day, status):
    env.storage.day_log.upsert(DayRecord(day, game.id, status, Source.USER, dt(4, 1, 10)))


def test_today_summary(env):
    a, b, c, d = (env.add(n, time(h, 0)) for n, h in [("A", 23), ("B", 11), ("C", 22), ("D", 21)])
    env.checklist.set_status(a.id, Status.CLEARED)
    env.checklist.set_status(c.id, Status.PARTIAL)
    env.checklist.set_status(d.id, Status.MISSED)
    s = env.stats.today_summary()
    assert (s.tracked, s.cleared, s.partial, s.missed, s.pending) == (4, 1, 1, 1, 1)
    assert s.due_soon == 1 and s.overdue == 0
    e = env.add("Late", time(9, 0))          # added past its deadline: untracked
    assert env.stats.today_summary().untracked == 1


def test_missing_streaks_sorted_worst_first(env):
    a, b, c = env.add("A"), env.add("B"), env.add("C")
    for i in range(1, 6):
        put(env, a, APR1 - timedelta(days=i), Status.MISSED)
    put(env, a, APR1 - timedelta(days=6), Status.CLEARED)
    for i in range(1, 3):
        put(env, b, APR1 - timedelta(days=i), Status.MISSED)
    put(env, c, APR1 - timedelta(days=1), Status.PARTIAL)      # partial: not missing
    missing = env.stats.missing()
    assert [(m.game.name, m.streak) for m in missing] == [("A", 5), ("B", 2)]
    assert missing[0].last_cleared == APR1 - timedelta(days=6)


def test_auto_missed_today_counts_in_streak(env):
    a = env.add("A", time(16, 0))
    put(env, a, APR1 - timedelta(days=1), Status.MISSED)
    env.clock.set(dt(4, 1, 17))
    env.day.sweep()
    assert env.stats.missing()[0].streak == 2


def test_overall_and_vendor_stats(env):
    a = env.add("A")
    for i, st in enumerate([Status.MISSED, Status.MISSED, Status.CLEARED, Status.PARTIAL], start=1):
        put(env, a, APR1 - timedelta(days=i), st)
    o = env.stats.overall()
    assert o.longest_streak == 2 and o.longest_streak_game.name == "A" and o.misses_7 == 2
    (v,) = env.stats.vendor_stats(30)
    assert (v.cleared, v.partial, v.missed) == (1, 1, 2) and v.rate == 0.25


def test_heatmap(env):
    a = env.add("A")
    put(env, a, APR1 - timedelta(days=1), Status.MISSED)
    hm = env.stats.heatmap(days=7)
    assert hm.days[-1] == APR1 and len(hm.days) == 7
    assert hm.cells[(a.id, APR1 - timedelta(days=1))] is Status.MISSED
    assert hm.cells[(a.id, APR1)] is Status.PENDING
    assert [g.name for g, _ in hm.games] == ["A"]


def test_upcoming_resets_window(env):
    env.add("Soon", time(12, 0))
    env.add("Later", time(20, 0))
    done = env.add("Done", time(11, 0))
    env.checklist.set_status(done.id, Status.CLEARED)
    assert [r.game.name for r in env.stats.upcoming_resets(3)] == ["Soon"]
    assert [r.game.name for r in env.stats.upcoming_resets(12)] == ["Soon", "Later"]
