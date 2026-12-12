from datetime import date

from gamechecklist.domain import dst


def test_2026_dates():
    days = {(c.region, c.forward): c.day for c in dst.dst_changes(2026)}
    assert days[("US", True)] == date(2026, 3, 8)
    assert days[("US", False)] == date(2026, 11, 1)
    assert days[("EU", True)] == date(2026, 3, 29)
    assert days[("EU", False)] == date(2026, 10, 25)


def test_2027_dates():
    days = {(c.region, c.forward): c.day for c in dst.dst_changes(2027)}
    assert days[("US", True)] == date(2027, 3, 14)
    assert days[("EU", True)] == date(2027, 3, 28)


def test_reminder_window():
    assert dst.active_reminders(date(2026, 12, 5)) == []
    assert [c.region for c in dst.active_reminders(date(2026, 11, 1))] == ["US"]
    assert [c.region for c in dst.active_reminders(date(2026, 10, 23))] == ["EU"]   # 2 days before
    assert dst.active_reminders(date(2026, 10, 22)) == []
    assert [c.region for c in dst.active_reminders(date(2026, 10, 29))] == ["EU"]
    # Oct 30: last day of the EU window (5 days after) and first of the US window (2 days before)
    assert [c.region for c in dst.active_reminders(date(2026, 10, 30))] == ["EU", "US"]
    assert [c.region for c in dst.active_reminders(date(2026, 10, 31))] == ["US"]
    assert "US" in dst.active_reminders(date(2026, 11, 1))[0].message
