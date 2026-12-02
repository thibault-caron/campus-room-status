from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.domain.calendar import (
    CalendarEvent,
    all_day_bounds,
    event_title,
    events_between,
    local_day_bounds,
    organizer_name,
    period_bounds,
    today,
)

PARIS = ZoneInfo("Europe/Paris")


def utc(day: int, hour: int, month: int = 1) -> datetime:
    return datetime(2025, month, day, hour, tzinfo=UTC)


def ev(start: datetime, end: datetime, **flags: bool) -> CalendarEvent:
    return CalendarEvent(title="E", start=start, end=end, organizer="", **flags)


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        CalendarEvent("E", datetime(2025, 1, 1), datetime(2025, 1, 2), "")  # noqa: DTZ001


def test_local_day_bounds_winter() -> None:
    assert local_day_bounds(date(2025, 1, 23), PARIS) == (utc(22, 23), utc(23, 23))


@pytest.mark.parametrize(
    ("day", "hours"),
    [(date(2025, 3, 30), 23), (date(2025, 10, 26), 25)],  # DST switches in Paris
)
def test_local_day_bounds_dst(day: date, hours: int) -> None:
    start, end = local_day_bounds(day, PARIS)
    assert end - start == timedelta(hours=hours)


def test_period_end_is_exclusive() -> None:
    start, end = period_bounds(date(2025, 1, 23), date(2025, 1, 24), PARIS)
    assert (start, end) == local_day_bounds(date(2025, 1, 23), PARIS)


def test_consecutive_periods_tile_without_duplicates() -> None:
    late = ev(utc(23, 22), utc(23, 23))  # 23:00 -> 00:00 Paris on the 23rd
    early = ev(utc(23, 23), utc(24, 1))  # 00:00 -> 02:00 Paris on the 24th
    day1 = events_between(
        [late, early], *period_bounds(date(2025, 1, 23), date(2025, 1, 24), PARIS)
    )
    day2 = events_between(
        [late, early], *period_bounds(date(2025, 1, 24), date(2025, 1, 25), PARIS)
    )
    assert day1 == [late]
    assert day2 == [early]


def test_event_spanning_midnight_belongs_to_both_days() -> None:
    night = ev(utc(23, 22), utc(24, 1))
    for day in (23, 24):
        bounds = period_bounds(date(2025, 1, day), date(2025, 1, day + 1), PARIS)
        assert events_between([night], *bounds) == [night]


def test_events_between_is_sorted_and_skips_inactive() -> None:
    b = ev(utc(23, 10), utc(23, 11))
    a = ev(utc(23, 8), utc(23, 9))
    cancelled = ev(utc(23, 9), utc(23, 10), cancelled=True)
    assert events_between([b, cancelled, a], utc(23, 0), utc(24, 0)) == [a, b]


def test_all_day_event_covers_the_local_day() -> None:
    # Google gives start.date=2025-01-23, end.date=2025-01-24 for a one-day event
    assert all_day_bounds(date(2025, 1, 23), date(2025, 1, 24), PARIS) == local_day_bounds(
        date(2025, 1, 23), PARIS
    )


def test_today_uses_campus_timezone() -> None:
    assert today(utc(22, 23, month=1), PARIS) == date(2025, 1, 23)  # 00:00 in Paris


@pytest.mark.parametrize(
    ("summary", "private", "expected"),
    [
        ("Cours", False, "Cours"),
        ("  Cours  ", False, "Cours"),
        ("Cours", True, "Réservé"),
        (None, False, "Réservé"),
        ("  ", False, "Réservé"),
    ],
)
def test_event_title(summary: str | None, private: bool, expected: str) -> None:
    assert event_title(summary, private=private) == expected


@pytest.mark.parametrize(
    ("display_name", "email", "expected"),
    [
        ("M. Dupont", "dupont@example.edu", "M. Dupont"),
        (None, "dupont@example.edu", "dupont@example.edu"),
        (" ", None, ""),
    ],
)
def test_organizer_name(display_name: str | None, email: str | None, expected: str) -> None:
    assert organizer_name(display_name, email) == expected
