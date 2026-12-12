from datetime import date, timedelta

from gamechecklist.domain import streaks
from gamechecklist.domain.models import Status as S

D = date(2026, 4, 1)


def hist(*statuses):
    """Oldest first, ending on D."""
    n = len(statuses)
    return {D - timedelta(days=n - 1 - i): s for i, s in enumerate(statuses)}


def test_streak_counts_trailing_missed():
    assert streaks.current_missed_streak(hist(S.CLEARED, S.MISSED, S.MISSED, S.MISSED)) == 3


def test_pending_today_is_ignored():
    assert streaks.current_missed_streak(hist(S.MISSED, S.MISSED, S.PENDING)) == 2


def test_partial_and_cleared_break_streak():
    assert streaks.current_missed_streak(hist(S.MISSED, S.PARTIAL, S.MISSED)) == 1
    assert streaks.current_missed_streak(hist(S.MISSED, S.MISSED, S.CLEARED)) == 0
    assert streaks.current_missed_streak(hist(S.MISSED, S.MISSED, S.PARTIAL)) == 0


def test_gap_breaks_streak():
    h = {D: S.MISSED, D - timedelta(days=2): S.MISSED}
    assert streaks.current_missed_streak(h) == 1


def test_empty():
    assert streaks.current_missed_streak({}) == 0
    assert streaks.longest_missed_streak({}) == 0
    assert streaks.last_cleared({}) is None


def test_longest():
    h = hist(S.MISSED, S.MISSED, S.CLEARED, S.MISSED, S.MISSED, S.MISSED, S.PARTIAL, S.MISSED)
    assert streaks.longest_missed_streak(h) == 3


def test_window_and_counts():
    h = hist(S.MISSED, S.MISSED, S.CLEARED, S.MISSED)
    assert streaks.misses_in_window(h, D, 2) == 1
    assert streaks.misses_in_window(h, D, 4) == 3
    assert streaks.last_cleared(h) == D - timedelta(days=1)
    c = streaks.status_counts(h, D - timedelta(days=3), D)
    assert c[S.MISSED] == 3 and c[S.CLEARED] == 1
