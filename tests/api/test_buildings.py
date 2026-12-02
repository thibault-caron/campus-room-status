from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tests.api.conftest import make_app


def test_buildings(client: TestClient) -> None:
    response = client.get("/api/v1/buildings")
    assert response.status_code == 200
    body = response.json()
    assert body["buildings"] == [
        {
            "id": "BAT-A",
            "name": "Bâtiment A - Informatique",
            "address": "10 rue de l'Innovation, 69000 Lyon",
            "floors": ["RDC", "1", "2"],
        },
        {
            "id": "BAT-B",
            "name": "Bâtiment B - Général",
            "address": "12 rue de l'Innovation, 69000 Lyon",
            "floors": ["RDC", "1"],
        },
    ]
    timestamp = datetime.strptime(body["timestamp"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    assert abs(datetime.now(UTC) - timestamp) < timedelta(minutes=1)


def test_buildings_without_cache_and_admin_down_is_503() -> None:
    with TestClient(make_app(mock_fail_admin=True)) as client:
        response = client.get("/api/v1/buildings")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "GOOGLE_UNAVAILABLE"
