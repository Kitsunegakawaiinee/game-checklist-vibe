from datetime import date, time, timedelta

import pytest

from gamechecklist.domain import day_rules
from gamechecklist.domain.models import DisplayState, Status

from .conftest import TZ, dt


@pytest.mark.parametrize("now, expected", [
    (dt(4, 2, 3, 0), date(2026, 4, 1)),
    (dt(4, 2, 6, 59), date(2026, 4, 1)),
    (dt(4, 2, 7, 0), date(2026, 4, 2)),
    (dt(4, 1, 7, 0), date(2026, 4, 1)),
    (dt(4, 1, 0, 0), date(2026, 3, 31)),
    (dt(4, 1, 23, 59), date(2026, 4, 1)),
])
def test_sheet_day_boundaries(now, expected):
    assert day_rules.sheet_day(now) == expected


def test_custom_cutoff():
    assert day_rules.sheet_day(dt(4, 2, 4, 30), time(5, 0)) == date(2026, 4, 1)
    assert day_rules.sheet_day(dt(4, 2, 5, 0), time(5, 0)) == date(2026, 4, 2)


@pytest.mark.parametrize("reset, expected", [
    (time(16, 0), dt(4, 1, 16)),
    (time(23, 0), dt(4, 1, 23)),
    (time(8, 0), dt(4, 1, 8)),
    (time(3, 0), dt(4, 2, 3)),    # early-morning resets belong to the previous sheet day
    (time(4, 0), dt(4, 2, 4)),
    (time(0, 0), dt(4, 2, 0)),    # crosses midnight
    (time(7, 0), dt(4, 2, 7)),    # equal to the cutoff: end of the window
    (time(6, 59), dt(4, 2, 6, 59)),
])
def test_deadline_inside_window(reset, expected):
    assert day_rules.deadline(reset, date(2026, 4, 1), time(7, 0), TZ) == expected


def test_deadline_always_inside_window():
    start = day_rules.window_start(date(2026, 4, 1), time(7, 0), TZ)
    end = day_rules.window_end(date(2026, 4, 1), time(7, 0), TZ)
    for minute in range(0, 24 * 60, 15):
        dl = day_rules.deadline(time(minute // 60, minute % 60), date(2026, 4, 1), time(7, 0), TZ)
        assert start < dl <= end


def test_display_state():
    dl = dt(4, 1, 16)
    f = day_rules.display_state
    assert f(None, dl, dt(4, 1, 10)) is DisplayState.UNTRACKED
    assert f(Status.CLEARED, dl, dt(4, 1, 20)) is DisplayState.CLEARED
    assert f(Status.PARTIAL, dl, dt(4, 1, 20)) is DisplayState.PARTIAL
    assert f(Status.MISSED, dl, dt(4, 1, 10)) is DisplayState.MISSED
    assert f(Status.PENDING, dl, dt(4, 1, 10)) is DisplayState.PENDING
    assert f(Status.PENDING, dl, dt(4, 1, 14, 30), 2) is DisplayState.DUE_SOON
    assert f(Status.PENDING, dl, dt(4, 1, 16)) is DisplayState.OVERDUE


def test_format_timedelta():
    fmt = day_rules.format_timedelta
    assert fmt(timedelta(hours=1, minutes=20)) == "1h 20m"
    assert fmt(timedelta(hours=3)) == "3h"
    assert fmt(timedelta(minutes=35)) == "35m"
    assert fmt(timedelta(seconds=20)) == "<1m"
    assert fmt(timedelta(days=1, hours=3)) == "1d 3h"
