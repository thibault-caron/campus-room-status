from datetime import UTC, datetime, timedelta

import pytest

from app.config import Settings
from app.domain.calendar import CalendarEvent
from app.domain.status import StatusRules
from app.schemas.common import RoomStatus

RULES = StatusRules(timedelta(minutes=30), ["maintenance", "travaux"])


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2025, 1, 23, hour, minute, tzinfo=UTC)


def ev(start: datetime, end: datetime, title: str = "Cours", **flags: bool) -> CalendarEvent:
    return CalendarEvent(title=title, start=start, end=end, organizer="M. Dupont", **flags)


COURSE_1 = ev(at(10), at(11), "Cours 1")
COURSE_2 = ev(at(11), at(12), "Cours 2")


def test_empty_calendar_is_available() -> None:
    state = RULES.evaluate([], at(10))
    assert (state.status, state.current_event, state.next_event) == (
        RoomStatus.AVAILABLE,
        None,
        None,
    )


@pytest.mark.parametrize(
    ("now", "status", "current", "next_"),
    [
        (at(9), RoomStatus.AVAILABLE, None, COURSE_1),
        (at(9, 31), RoomStatus.UPCOMING, None, COURSE_1),
        (at(10), RoomStatus.OCCUPIED, COURSE_1, COURSE_2),  # start is inclusive
        (at(10, 59), RoomStatus.OCCUPIED, COURSE_1, COURSE_2),
        (at(11), RoomStatus.OCCUPIED, COURSE_2, None),  # back-to-back: switch exactly at 11:00
        (at(12), RoomStatus.AVAILABLE, None, None),  # end is exclusive
    ],
)
def test_back_to_back_events(
    now: datetime,
    status: RoomStatus,
    current: CalendarEvent | None,
    next_: CalendarEvent | None,
) -> None:
    state = RULES.evaluate([COURSE_2, COURSE_1], now)  # input order does not matter
    assert (state.status, state.current_event, state.next_event) == (status, current, next_)


def test_upcoming_threshold_is_strict() -> None:
    assert RULES.evaluate([COURSE_1], at(9, 30)).status is RoomStatus.AVAILABLE  # exactly 30 min
    assert RULES.evaluate(
        [COURSE_1],
        at(
            9,
            30,
        )
        + timedelta(seconds=1),
    ).status is (RoomStatus.UPCOMING)


def test_occupied_with_a_gap_shows_next_event() -> None:
    later = ev(at(16, 30), at(18, 30), "Cours Base de données")
    state = RULES.evaluate([ev(at(14), at(16)), later], at(14, 30))
    assert state.status is RoomStatus.OCCUPIED
    assert state.next_event == later


@pytest.mark.parametrize(
    "title",
    ["Maintenance", "MAINTENANCE vidéoprojecteur", "Travaux électriques", "Salle en travaux"],
)
def test_ongoing_maintenance_event(title: str) -> None:
    maintenance = ev(at(8), at(18), title)
    state = RULES.evaluate([maintenance], at(10))
    assert state.status is RoomStatus.MAINTENANCE
    assert state.current_event == maintenance


@pytest.mark.parametrize("title", ["Cours de maintenance-informatique", "Maintenancier", "Cours"])
def test_maintenance_keyword_matching(title: str) -> None:
    # whole word, so "maintenance-informatique" matches but "Maintenancier" does not
    expected = title.startswith("Cours de")
    assert RULES.is_maintenance(ev(at(8), at(9), title)) is expected


def test_accented_keyword_matches_unaccented_title() -> None:
    rules = StatusRules(timedelta(minutes=30), ["Sécurité"])
    assert rules.is_maintenance(ev(at(8), at(9), "Controle securite"))


def test_maintenance_has_priority_over_a_concurrent_course() -> None:
    course = ev(at(10), at(11), "Cours")
    maintenance = ev(at(9), at(12), "Maintenance")
    state = RULES.evaluate([course, maintenance], at(10, 30))
    assert state.status is RoomStatus.MAINTENANCE
    assert state.current_event == maintenance


def test_future_maintenance_is_just_upcoming() -> None:
    maintenance = ev(at(10), at(12), "Maintenance")
    state = RULES.evaluate([maintenance], at(9, 45))
    assert state.status is RoomStatus.UPCOMING
    assert state.next_event == maintenance


def test_overlapping_courses_show_the_earliest_as_current() -> None:
    first = ev(at(10), at(12), "A")
    second = ev(at(11), at(13), "B")
    state = RULES.evaluate([second, first], at(11, 30))
    assert state.current_event == first
    assert state.next_event is None  # B already started: it is not "next"


@pytest.mark.parametrize("flag", ["cancelled", "declined"])
def test_cancelled_and_declined_events_are_ignored(flag: str) -> None:
    ignored = ev(at(10), at(11), "Cours", **{flag: True})
    state = RULES.evaluate([ignored, COURSE_2], at(10, 45))
    assert state.status is RoomStatus.UPCOMING
    assert state.next_event == COURSE_2


def test_zero_length_event_is_ignored() -> None:
    assert RULES.evaluate([ev(at(10), at(10))], at(10)).status is RoomStatus.AVAILABLE


def test_rules_from_settings() -> None:
    settings = Settings(
        _env_file=None,
        upcoming_threshold_minutes=15,
        maintenance_keywords=["fermé"],
    )
    rules = StatusRules.from_settings(settings)
    assert rules.upcoming_threshold == timedelta(minutes=15)
    assert rules.is_maintenance(ev(at(8), at(9), "Salle FERME"))


def test_rules_require_a_keyword() -> None:
    with pytest.raises(ValueError, match="keyword"):
        StatusRules(timedelta(minutes=30), [" "])
