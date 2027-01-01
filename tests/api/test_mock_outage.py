"""Degraded mode end to end, through the demo switch."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.api.conftest import make_app

OUTAGE = "/mock/outage"


@pytest.fixture
def demo() -> Iterator[TestClient]:
    with TestClient(make_app(mock_controls=True)) as client:
        yield client


@pytest.mark.parametrize("source", ["admin", "calendar"])
def test_outage_degrades_but_keeps_serving_then_recovers(demo: TestClient, source: str) -> None:
    before = demo.get("/api/v1/rooms").json()["rooms"]

    assert demo.put(OUTAGE, json={source: True}).json()["status"] == "degraded"
    health = demo.get("/api/v1/health")
    assert (health.status_code, health.json()["status"]) == (200, "degraded")
    assert health.json()[f"google_{source}_api_connected"] is False
    rooms = demo.get("/api/v1/rooms")
    assert rooms.status_code == 200
    assert [r["code"] for r in rooms.json()["rooms"]] == [r["code"] for r in before]

    assert demo.put(OUTAGE, json={}).json()["status"] == "healthy"


def test_unknown_source_is_rejected(demo: TestClient) -> None:
    response = demo.put(OUTAGE, json={"calender": True})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_switch_is_absent_by_default(client: TestClient) -> None:
    assert client.put(OUTAGE, json={}).status_code == 404


def test_switch_is_absent_with_the_google_provider() -> None:
    settings = Settings(
        _env_file=None,
        google_provider="google",
        google_service_account_file=Path("unused.json"),
        google_admin_email="admin@campus.example",
        mock_controls=True,
    )
    # No lifespan here: the key file is never read.

    client = TestClient(create_app(settings))
    assert client.put(OUTAGE, json={}).status_code == 404
