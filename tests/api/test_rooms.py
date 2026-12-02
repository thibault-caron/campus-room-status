from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.providers import MockProvider
from tests.api.conftest import make_app

ALL_CODES = [
    "AMPHI-A",
    "AMPHI-B",
    "BOX-01",
    "LAB-INFO-1",
    "LAB-INFO-2",
    "SALLE-A101",
    "SALLE-B101",
    "SALLE-B102",
]
# Mock scenario at startup (app/providers/mock_provider.py)
STATUS = {
    "AMPHI-A": "occupied",
    "LAB-INFO-1": "upcoming",
    "LAB-INFO-2": "occupied",
    "SALLE-A101": "maintenance",
    "AMPHI-B": "available",
    "SALLE-B101": "occupied",
    "SALLE-B102": "available",
    "BOX-01": "available",
}


def get_rooms(client: TestClient, query: str = "") -> dict[str, Any]:
    response = client.get(f"/api/v1/rooms?{query}")
    assert response.status_code == 200, response.json()
    body: dict[str, Any] = response.json()
    assert body["count"] == len(body["rooms"])
    return body


def codes(body: dict[str, Any]) -> list[str]:
    return [room["code"] for room in body["rooms"]]


# --- shape --------------------------------------------------------------------------------


def test_all_rooms_by_default(client: TestClient) -> None:
    body = get_rooms(client)
    assert set(body) == {"timestamp", "filters", "count", "rooms"}
    assert body["filters"] == {}
    assert codes(body) == ALL_CODES  # default order: code
    assert {r["code"]: r["status"] for r in body["rooms"]} == STATUS


def test_room_shape(client: TestClient) -> None:
    rooms = {r["code"]: r for r in get_rooms(client)["rooms"]}
    amphi = rooms["AMPHI-A"]
    assert set(amphi) == {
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
    assert amphi["name"] == "Amphithéâtre A"
    assert amphi["building"] == {"id": "BAT-A", "name": "Bâtiment A - Informatique"}
    assert (amphi["floor"], amphi["capacity"], amphi["type"]) == ("1", 150, "Cours magistral")
    assert amphi["current_event"]["title"] == "Cours Architecture Logicielle"
    assert amphi["current_event"]["organizer"] == "M. Dupont"
    assert amphi["current_event"]["start"].endswith("Z")
    assert amphi["next_event"]["title"] == "Cours Base de données"

    assert rooms["LAB-INFO-1"]["current_event"] is None
    assert rooms["LAB-INFO-1"]["next_event"]["title"] == "TP DevOps"
    assert rooms["SALLE-A101"]["current_event"]["title"] == "Maintenance vidéoprojecteur"
    assert rooms["SALLE-B101"]["current_event"]["title"] == "Réservé"
    # back-to-back: group 1 is current, group 2 next
    assert rooms["LAB-INFO-2"]["current_event"]["end"] == rooms["LAB-INFO-2"]["next_event"]["start"]

    box = rooms["BOX-01"]
    assert (box["building"], box["floor"], box["next_event"]) == (None, None, None)


# --- filters ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "expected_filters", "expected_codes"),
    [
        (
            "building=BAT-A",
            {"building": "BAT-A"},
            ["AMPHI-A", "LAB-INFO-1", "LAB-INFO-2", "SALLE-A101"],
        ),
        (
            "building=bat-b",
            {"building": "bat-b"},
            ["AMPHI-B", "SALLE-B101", "SALLE-B102"],
        ),
        ("building=BAT-Z", {"building": "BAT-Z"}, []),
        ("type=tp", {"type": "tp"}, ["LAB-INFO-1", "LAB-INFO-2"]),
        ("type=reunion", {"type": "reunion"}, ["SALLE-B101"]),
        (
            "status=available",
            {"status": "available"},
            ["AMPHI-B", "BOX-01", "SALLE-B102"],
        ),
        ("status=OCCUPIED", {"status": "occupied"}, ["AMPHI-A", "LAB-INFO-2", "SALLE-B101"]),
        ("status=upcoming", {"status": "upcoming"}, ["LAB-INFO-1"]),
        ("status=maintenance", {"status": "maintenance"}, ["SALLE-A101"]),
        ("capacity_min=40", {"capacity_min": 40}, ["AMPHI-A", "AMPHI-B", "SALLE-A101"]),
        ("capacity_max=12", {"capacity_max": 12}, ["BOX-01", "SALLE-B101"]),
        (
            "capacity_min=20&capacity_max=40",
            {"capacity_min": 20, "capacity_max": 40},
            ["LAB-INFO-1", "LAB-INFO-2", "SALLE-A101", "SALLE-B102"],
        ),
        (
            "capacity_min=30&capacity_max=30",
            {"capacity_min": 30, "capacity_max": 30},
            ["LAB-INFO-1"],
        ),
    ],
)
def test_filters(
    client: TestClient, query: str, expected_filters: dict[str, Any], expected_codes: list[str]
) -> None:
    body = get_rooms(client, query)
    assert body["filters"] == expected_filters
    assert codes(body) == expected_codes


def test_contract_example_query(client: TestClient) -> None:
    body = get_rooms(client, "building=BAT-A&status=available")
    assert body["filters"] == {"building": "BAT-A", "status": "available"}
    assert body["count"] == 0


def test_combined_filters_and_sort(client: TestClient) -> None:
    body = get_rooms(client, "type=TP&capacity_min=20&sort=capacity&order=asc")
    assert body["filters"] == {"type": "TP", "capacity_min": 20}  # no sort/order echo (Q10)
    assert codes(body) == ["LAB-INFO-2", "LAB-INFO-1"]


def test_unknown_query_params_are_ignored(client: TestClient) -> None:
    assert codes(get_rooms(client, "foo=bar")) == ALL_CODES


# --- sort ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "expected_codes"),
    [
        (
            "sort=name",  # accent-insensitive: "Amphithéâtre A" < "BOX-01" < "Laboratoire..."
            [
                "AMPHI-A",
                "AMPHI-B",
                "BOX-01",
                "LAB-INFO-1",
                "LAB-INFO-2",
                "SALLE-A101",
                "SALLE-B102",
                "SALLE-B101",  # "Salle B102" < "Salle de réunion B101"
            ],
        ),
        (
            "sort=capacity",
            [
                "BOX-01",
                "SALLE-B101",
                "SALLE-B102",
                "LAB-INFO-2",
                "LAB-INFO-1",
                "SALLE-A101",
                "AMPHI-A",
                "AMPHI-B",
            ],
        ),
        (
            "sort=capacity&order=desc",
            [
                "AMPHI-B",
                "AMPHI-A",
                "SALLE-A101",
                "LAB-INFO-1",
                "LAB-INFO-2",
                "SALLE-B102",
                "SALLE-B101",
                "BOX-01",
            ],
        ),
        (
            "sort=status",  # available, upcoming, occupied, maintenance; ties by name
            [
                "AMPHI-B",
                "BOX-01",
                "SALLE-B102",
                "LAB-INFO-1",
                "AMPHI-A",
                "LAB-INFO-2",
                "SALLE-B101",
                "SALLE-A101",
            ],
        ),
        (
            "sort=STATUS&order=DESC",  # ties keep ascending name order
            [
                "SALLE-A101",
                "AMPHI-A",
                "LAB-INFO-2",
                "SALLE-B101",
                "LAB-INFO-1",
                "AMPHI-B",
                "BOX-01",
                "SALLE-B102",
            ],
        ),
        ("order=desc", list(reversed(ALL_CODES))),
    ],
)
def test_sort(client: TestClient, query: str, expected_codes: list[str]) -> None:
    assert codes(get_rooms(client, query)) == expected_codes


def test_sort_by_name_desc_is_reverse_of_asc(client: TestClient) -> None:
    asc = codes(get_rooms(client, "sort=name"))
    assert codes(get_rooms(client, "sort=name&order=desc")) == list(reversed(asc))


# --- invalid parameters -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "message"),
    [
        (
            "status=free",
            "Le paramètre 'status' est invalide : valeur attendue parmi "
            "'available', 'occupied', 'upcoming' ou 'maintenance'",
        ),
        (
            "sort=code",
            "Le paramètre 'sort' est invalide : valeur attendue parmi "
            "'name', 'capacity' ou 'status'",
        ),
        ("order=up", "Le paramètre 'order' est invalide : valeur attendue parmi 'asc' ou 'desc'"),
        (
            "capacity_min=abc",
            "Le paramètre 'capacity_min' est invalide : un nombre entier est attendu",
        ),
        (
            "capacity_max=1.5",
            "Le paramètre 'capacity_max' est invalide : un nombre entier est attendu",
        ),
        (
            "capacity_min=-1",
            "Le paramètre 'capacity_min' est invalide : doit être supérieur ou égal à 0",
        ),
        (
            "capacity_min=50&capacity_max=20",
            "Le paramètre 'capacity_min' est invalide : doit être inférieur ou égal à capacity_max",
        ),
        ("building=", "Le paramètre 'building' est invalide : ne doit pas être vide"),
        ("type=", "Le paramètre 'type' est invalide : ne doit pas être vide"),
    ],
)
def test_invalid_parameters(client: TestClient, query: str, message: str) -> None:
    response = client.get(f"/api/v1/rooms?{query}")
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "INVALID_PARAMETER"
    assert error["message"] == message


# --- degraded mode ------------------------------------------------------------------------


@pytest.mark.parametrize("failing", ["mock_fail_admin", "mock_fail_calendar"])
def test_no_cache_and_google_down_is_503(failing: str) -> None:
    with TestClient(make_app(**{failing: True})) as client:
        response = client.get("/api/v1/rooms")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "GOOGLE_UNAVAILABLE"


def test_google_down_after_warm_up_serves_cached_rooms() -> None:
    app = make_app()
    with TestClient(app) as client:
        provider = app.state.data._provider
        assert isinstance(provider, MockProvider)
        provider.fail_admin = provider.fail_calendar = True
        body = get_rooms(client)
    assert codes(body) == ALL_CODES
    assert {r["code"]: r["status"] for r in body["rooms"]} == STATUS
