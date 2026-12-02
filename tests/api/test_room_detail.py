"""`GET /rooms/{code}` and `GET /rooms/{code}/schedule` on the mock provider."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.providers import MockProvider
from tests.api.conftest import make_app

TZ = ZoneInfo("Europe/Paris")
ROOM_FIELDS = {
    "code",
    "name",
    "building",
    "floor",
    "capacity",
    "type",
    "status",
    "current_event",
    "next_event",
}


def get_ok(client: TestClient, url: str) -> dict[str, Any]:
    response = client.get(url)
    assert response.status_code == 200, response.json()
    body: dict[str, Any] = response.json()
    return body


def get_error(client: TestClient, url: str, status: int, code: str) -> str:
    response = client.get(url)
    assert response.status_code == status, response.json()
    error = response.json()["error"]
    assert error["code"] == code
    message: str = error["message"]
    return message


def parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def campus_today() -> date:
    return datetime.now(TZ).date()


def schedule(client: TestClient, code: str, start: str, end: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = get_ok(
        client, f"/api/v1/rooms/{code}/schedule?start={start}&end={end}"
    )["events"]
    return events


# --- GET /rooms/{code} ---------------------------------------------------------------------


def test_room_detail_shape(client: TestClient) -> None:
    body = get_ok(client, "/api/v1/rooms/AMPHI-A")
    assert set(body) == {"timestamp", "room"}
    room = body["room"]
    assert set(room) == ROOM_FIELDS | {"schedule_today"}  # building + floor included (Q4)
    assert room["building"] == {"id": "BAT-A", "name": "Bâtiment A - Informatique"}
    assert room["floor"] == "1"
    assert room["status"] == "occupied"
    assert room["current_event"]["title"] == "Cours Architecture Logicielle"
    assert room["current_event"] in room["schedule_today"]


def test_room_detail_matches_rooms_list(client: TestClient) -> None:
    listed = get_ok(client, "/api/v1/rooms")["rooms"]
    for room in listed:
        detail = get_ok(client, f"/api/v1/rooms/{room['code']}")["room"]
        assert {k: detail[k] for k in ROOM_FIELDS} == room


def test_room_code_is_case_insensitive(client: TestClient) -> None:
    assert get_ok(client, "/api/v1/rooms/amphi-a")["room"]["code"] == "AMPHI-A"
    body = get_ok(client, "/api/v1/rooms/Lab-Info-1/schedule")
    assert body["room_code"] == "LAB-INFO-1"


def test_room_without_building(client: TestClient) -> None:
    room = get_ok(client, "/api/v1/rooms/BOX-01")["room"]
    assert room["building"] is None
    assert room["schedule_today"] == []


def test_unknown_room_is_404(client: TestClient) -> None:
    for url in ("/api/v1/rooms/NOPE", "/api/v1/rooms/NOPE/schedule"):
        message = get_error(client, url, 404, "ROOM_NOT_FOUND")
        assert message == "La salle avec le code 'NOPE' n'existe pas"


def test_schedule_today_is_the_campus_day(client: TestClient) -> None:
    room = get_ok(client, "/api/v1/rooms/LAB-INFO-2")["room"]
    day = campus_today()
    day_start = datetime.combine(day, datetime.min.time(), tzinfo=TZ)
    day_end = day_start + timedelta(days=1)
    events = room["schedule_today"]
    assert [e["title"] for e in events] == ["TP Réseaux - groupe 1", "TP Réseaux - groupe 2"]
    for event in events:
        assert parse(event["start"]) < day_end and parse(event["end"]) > day_start
    # same as the default /schedule period (today)
    assert events == get_ok(client, "/api/v1/rooms/LAB-INFO-2/schedule")["events"]


def test_schedule_today_hides_cancelled_and_declined_events(client: TestClient) -> None:
    room = get_ok(client, "/api/v1/rooms/SALLE-B102")["room"]
    assert room["status"] == "available"
    assert room["schedule_today"] == []


def test_schedule_today_shows_private_and_maintenance_events(client: TestClient) -> None:
    private = get_ok(client, "/api/v1/rooms/SALLE-B101")["room"]["schedule_today"]
    assert [(e["title"], e["organizer"]) for e in private] == [("Réservé", "Mme Martin")]
    maintenance = get_ok(client, "/api/v1/rooms/SALLE-A101")["room"]["schedule_today"]
    assert [e["title"] for e in maintenance] == ["Maintenance vidéoprojecteur"]


# --- GET /rooms/{code}/schedule ------------------------------------------------------------


def test_schedule_shape_and_period_echo(client: TestClient) -> None:
    body = get_ok(client, "/api/v1/rooms/AMPHI-A/schedule?start=2025-01-23&end=2025-01-24")
    assert set(body) == {"room_code", "period", "events"}
    assert body["room_code"] == "AMPHI-A"
    assert body["period"] == {"start": "2025-01-23", "end": "2025-01-24"}
    events = body["events"]
    assert events, "the mock timetable books AMPHI-A on weekdays"
    assert set(events[0]) == {"title", "start", "end", "organizer"}
    assert all(e["start"].endswith("Z") for e in events)
    starts = [parse(e["start"]) for e in events]
    assert starts == sorted(starts)


def test_schedule_defaults(client: TestClient) -> None:
    day = campus_today()
    body = get_ok(client, "/api/v1/rooms/AMPHI-A/schedule")
    assert body["period"] == {"start": str(day), "end": str(day + timedelta(days=1))}
    body = get_ok(client, "/api/v1/rooms/AMPHI-A/schedule?start=2025-01-23")
    assert body["period"] == {"start": "2025-01-23", "end": "2025-01-24"}
    tomorrow = day + timedelta(days=1)
    body = get_ok(client, f"/api/v1/rooms/AMPHI-A/schedule?end={tomorrow}")
    assert body["period"] == {"start": str(day), "end": str(tomorrow)}


def test_end_is_exclusive_and_periods_tile(client: TestClient) -> None:
    """`23→24` + `24→25` == `23→25`, with no event returned twice (Q5)."""
    for code in ("AMPHI-A", "LAB-INFO-1", "SALLE-B101"):
        day_23 = schedule(client, code, "2025-01-23", "2025-01-24")
        day_24 = schedule(client, code, "2025-01-24", "2025-01-25")
        both = schedule(client, code, "2025-01-23", "2025-01-25")
        assert day_23 and day_24
        assert day_23 + day_24 == both
        assert not [e for e in day_23 if e in day_24]
        midnight = datetime(2025, 1, 24, tzinfo=TZ).astimezone(UTC)
        assert all(parse(e["end"]) <= midnight for e in day_23)
        assert all(parse(e["start"]) >= midnight for e in day_24)


def test_period_in_campus_time_across_dst(client: TestClient) -> None:
    """2025-03-31 is the Monday after the switch to summer time: 08:00 Paris = 06:00 UTC."""
    events = schedule(client, "AMPHI-A", "2025-03-31", "2025-04-01")
    assert events
    assert all(e["start"].startswith("2025-03-31T") for e in events)
    assert min(parse(e["start"]) for e in events).hour >= 6


@pytest.mark.parametrize(
    ("query", "code", "message"),
    [
        (
            "start=2025-01-24&end=2025-01-23",
            "INVALID_DATE_RANGE",
            "La date de fin doit être postérieure à la date de début",
        ),
        (
            "start=2025-01-23&end=2025-01-23",
            "INVALID_DATE_RANGE",
            "La date de fin doit être postérieure à la date de début",
        ),
        (
            "start=2025-01-01&end=2025-02-02",
            "INVALID_DATE_RANGE",
            "La période demandée ne doit pas dépasser 31 jours",
        ),
        (
            "start=23-01-2025",
            "INVALID_PARAMETER",
            "Le paramètre 'start' est invalide : une date au format AAAA-MM-JJ est attendue",
        ),
        (
            "end=2025-02-30",
            "INVALID_PARAMETER",
            "Le paramètre 'end' est invalide : une date au format AAAA-MM-JJ est attendue",
        ),
    ],
)
def test_invalid_schedule_parameters(
    client: TestClient, query: str, code: str, message: str
) -> None:
    url = f"/api/v1/rooms/AMPHI-A/schedule?{query}"
    assert get_error(client, url, 400, code) == message


def test_max_period_is_accepted(client: TestClient) -> None:
    body = get_ok(client, "/api/v1/rooms/AMPHI-A/schedule?start=2025-01-01&end=2025-02-01")
    assert body["period"] == {"start": "2025-01-01", "end": "2025-02-01"}


def test_max_period_is_configurable() -> None:
    with TestClient(make_app(schedule_max_days=7)) as client:
        url = "/api/v1/rooms/AMPHI-A/schedule?start=2025-01-01&end=2025-01-09"
        message = get_error(client, url, 400, "INVALID_DATE_RANGE")
    assert message == "La période demandée ne doit pas dépasser 7 jours"


# --- degraded mode ------------------------------------------------------------------------


def test_google_down_after_warm_up() -> None:
    """Today is served from the cached window; a period never fetched has nothing to serve."""
    app = make_app()
    with TestClient(app) as client:
        before = get_ok(client, "/api/v1/rooms/AMPHI-A")["room"]
        provider = app.state.data._provider
        assert isinstance(provider, MockProvider)
        provider.fail_admin = provider.fail_calendar = True

        after = get_ok(client, "/api/v1/rooms/AMPHI-A")["room"]
        assert after["schedule_today"] == before["schedule_today"]
        assert get_ok(client, "/api/v1/rooms/AMPHI-A/schedule")["events"] == after["schedule_today"]
        get_error(
            client,
            "/api/v1/rooms/AMPHI-A/schedule?start=2025-01-23",
            503,
            "GOOGLE_UNAVAILABLE",
        )


def test_no_cache_and_google_down_is_503() -> None:
    with TestClient(make_app(mock_fail_calendar=True)) as client:
        get_error(client, "/api/v1/rooms/AMPHI-A", 503, "GOOGLE_UNAVAILABLE")
