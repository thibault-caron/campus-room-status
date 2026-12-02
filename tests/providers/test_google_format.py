import logging
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.domain.calendar import local_day_bounds
from app.providers.google_format import (
    building_from_google,
    event_from_google,
    format_address,
    room_from_google,
    rooms_from_google,
)

PARIS = ZoneInfo("Europe/Paris")
ROOM_CALENDAR = "c_amphi-a@resource.calendar.google.com"


def resource(**overrides: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "resourceId": "1001",
        "resourceName": "AMPHI-A",
        "resourceEmail": ROOM_CALENDAR,
        "resourceCategory": "CONFERENCE_ROOM",
        "resourceType": "Cours magistral",
        "userVisibleDescription": "Amphithéâtre A\nVidéoprojecteur, 150 places",
        "buildingId": "BAT-A",
        "floorName": "1",
        "capacity": 150,
    }
    raw.update(overrides)
    return {k: v for k, v in raw.items() if v is not None}


# --- buildings --------------------------------------------------------------------------


def test_format_address() -> None:
    address = {
        "addressLines": ["10 rue de l'Innovation", " "],
        "postalCode": "69000",
        "locality": "Lyon",
        "regionCode": "FR",
    }
    assert format_address(address) == "10 rue de l'Innovation, 69000 Lyon"
    assert format_address({"addressLines": ["10 rue de l'Innovation"]}) == "10 rue de l'Innovation"
    assert format_address(None) == ""


def test_building_name_falls_back_to_id() -> None:
    building = building_from_google({"buildingId": "BAT-C", "floorNames": ["RDC"]})
    assert (building.name, building.address, building.floors) == ("BAT-C", "", ("RDC",))


# --- rooms ------------------------------------------------------------------------------


def test_room_mapping() -> None:
    room = room_from_google(resource())
    assert room is not None
    assert room.code == "AMPHI-A"  # resourceName (Q1)
    assert room.name == "Amphithéâtre A"  # first line of userVisibleDescription
    assert (room.building_id, room.floor, room.capacity, room.type) == (
        "BAT-A",
        "1",
        150,
        "Cours magistral",
    )
    assert room.calendar_id == ROOM_CALENDAR


def test_room_fallbacks() -> None:
    room = room_from_google(
        resource(
            resourceName="  BOX-01 ",
            userVisibleDescription=None,
            resourceType=None,
            buildingId=None,
            floorName=None,
            capacity=None,
        )
    )
    assert room is not None
    assert (room.code, room.name, room.type) == ("BOX-01", "BOX-01", "CONFERENCE_ROOM")
    assert (room.building_id, room.floor, room.capacity) == (None, None, 0)


@pytest.mark.parametrize("category", ["OTHER", "CATEGORY_UNKNOWN", None])
def test_only_conference_rooms_are_rooms(category: str | None) -> None:
    assert room_from_google(resource(resourceCategory=category)) is None


@pytest.mark.parametrize("missing", ["resourceName", "resourceEmail"])
def test_unusable_resources_are_skipped(missing: str) -> None:
    assert room_from_google(resource(**{missing: None})) is None


def test_duplicate_codes_keep_smallest_resource_id(caplog: pytest.LogCaptureFixture) -> None:
    rooms = rooms_from_google(
        [
            resource(resourceId="2002", resourceName="amphi-a"),
            resource(resourceId="1001"),
            resource(resourceId="3003", resourceName="LAB-1", resourceEmail="c_lab@x"),
        ]
    )
    assert [(r.code, r.resource_id) for r in rooms] == [("AMPHI-A", "1001"), ("LAB-1", "3003")]
    assert caplog.record_tuples == [
        (
            "app.providers.google_format",
            logging.WARNING,
            "Duplicate room code 'amphi-a': keeping resource 1001, ignoring 2002",
        )
    ]


# --- events -----------------------------------------------------------------------------


def google_event(**overrides: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "status": "confirmed",
        "summary": "Cours Architecture Logicielle",
        "start": {"dateTime": "2025-01-23T15:00:00+01:00", "timeZone": "Europe/Paris"},
        "end": {"dateTime": "2025-01-23T17:00:00+01:00", "timeZone": "Europe/Paris"},
        "organizer": {"email": "dupont@campus.example", "displayName": "M. Dupont"},
        "attendees": [
            {"email": "dupont@campus.example", "responseStatus": "accepted"},
            {"email": ROOM_CALENDAR.upper(), "resource": True, "responseStatus": "accepted"},
        ],
    }
    raw.update(overrides)
    return raw


def test_event_mapping() -> None:
    event = event_from_google(google_event(), ROOM_CALENDAR, PARIS)
    assert event.title == "Cours Architecture Logicielle"
    assert event.start == datetime(2025, 1, 23, 14, tzinfo=UTC)
    assert event.end == datetime(2025, 1, 23, 16, tzinfo=UTC)
    assert event.organizer == "M. Dupont"
    assert event.is_active


def test_event_in_utc_with_z() -> None:
    event = event_from_google(
        google_event(start={"dateTime": "2025-01-23T14:00:00Z"}), ROOM_CALENDAR, PARIS
    )
    assert event.start == datetime(2025, 1, 23, 14, tzinfo=UTC)


def test_all_day_event() -> None:
    event = event_from_google(
        google_event(start={"date": "2025-01-23"}, end={"date": "2025-01-24"}),
        ROOM_CALENDAR,
        PARIS,
    )
    assert (event.start, event.end) == local_day_bounds(datetime(2025, 1, 23).date(), PARIS)  # noqa: DTZ001


@pytest.mark.parametrize("visibility", ["private", "confidential"])
def test_private_event(visibility: str) -> None:
    event = event_from_google(google_event(visibility=visibility), ROOM_CALENDAR, PARIS)
    assert event.title == "Réservé"


def test_untitled_event_and_organizer_without_name() -> None:
    raw = google_event(organizer={"email": "dupont@campus.example"})
    del raw["summary"]
    event = event_from_google(raw, ROOM_CALENDAR, PARIS)
    assert (event.title, event.organizer) == ("Réservé", "dupont@campus.example")


def test_cancelled_event() -> None:
    assert event_from_google(google_event(status="cancelled"), ROOM_CALENDAR, PARIS).cancelled


def test_event_declined_by_the_room() -> None:
    raw = google_event()
    raw["attendees"][1]["responseStatus"] = "declined"
    assert event_from_google(raw, ROOM_CALENDAR, PARIS).declined


def test_event_declined_by_someone_else_is_kept() -> None:
    raw = google_event()
    raw["attendees"][0]["responseStatus"] = "declined"
    assert not event_from_google(raw, ROOM_CALENDAR, PARIS).declined
