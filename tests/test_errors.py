from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Literal

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import (
    ApiError,
    GoogleUnavailable,
    InvalidDateRange,
    RateLimitExceeded,
    RoomNotFound,
)
from app.main import create_app

FROZEN = datetime(2025, 1, 23, 14, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.errors.now_utc", lambda: FROZEN)


@pytest.fixture
def client() -> Iterator[TestClient]:
    app: FastAPI = create_app(Settings(_env_file=None))

    @app.get("/raise/{kind}")
    def raise_error(kind: str) -> None:
        errors: dict[str, ApiError] = {
            "room": RoomNotFound("XXX"),
            "range": InvalidDateRange(),
            "rate": RateLimitExceeded(42),
            "google": GoogleUnavailable(),
        }
        if kind == "crash":
            raise RuntimeError("boom")
        raise errors[kind]

    @app.get("/params")
    def params(
        capacity_min: int | None = Query(default=None, ge=0),
        order: Literal["asc", "desc"] = "asc",
        day: str = Query(),
    ) -> dict[str, str]:
        return {"ok": "yes"}

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_room_not_found_matches_contract_example(client: TestClient) -> None:
    response = client.get("/raise/room")
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "ROOM_NOT_FOUND",
            "message": "La salle avec le code 'XXX' n'existe pas",
            "timestamp": "2025-01-23T14:30:00Z",
        }
    }


@pytest.mark.parametrize(
    ("kind", "status", "code"),
    [
        ("range", 400, "INVALID_DATE_RANGE"),
        ("rate", 429, "RATE_LIMIT_EXCEEDED"),
        ("google", 503, "GOOGLE_UNAVAILABLE"),
        ("crash", 500, "INTERNAL_ERROR"),
    ],
)
def test_api_errors(client: TestClient, kind: str, status: int, code: str) -> None:
    response = client.get(f"/raise/{kind}")
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_rate_limit_sets_retry_after(client: TestClient) -> None:
    response = client.get("/raise/rate")
    assert response.headers["Retry-After"] == "42"
    assert response.json()["error"]["message"] == "Trop de requêtes, réessayez dans 42 secondes"


def test_unknown_route(client: TestClient) -> None:
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Ressource introuvable",
        "timestamp": "2025-01-23T14:30:00Z",
    }


def test_method_not_allowed(client: TestClient) -> None:
    response = client.post("/params")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


@pytest.mark.parametrize(
    ("query", "message"),
    [
        (
            "day=x&capacity_min=abc",
            "Le paramètre 'capacity_min' est invalide : un nombre entier est attendu",
        ),
        (
            "day=x&capacity_min=-1",
            "Le paramètre 'capacity_min' est invalide : doit être supérieur ou égal à 0",
        ),
        (
            "day=x&order=up",
            "Le paramètre 'order' est invalide : valeur attendue parmi 'asc' ou 'desc'",
        ),
        ("", "Le paramètre 'day' est invalide : paramètre obligatoire"),
    ],
)
def test_validation_errors_become_400(client: TestClient, query: str, message: str) -> None:
    response = client.get(f"/params?{query}")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"
    assert response.json()["error"]["message"] == message
