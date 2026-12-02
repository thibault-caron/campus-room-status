import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from tests.api.conftest import make_app


@pytest.fixture
def limited() -> TestClient:
    return TestClient(make_app(rate_limit="3/minute"))


def test_429_in_standard_error_format(limited: TestClient) -> None:
    with limited as client:
        for _ in range(3):
            assert client.get("/api/v1/rooms").status_code == 200
        response = client.get("/api/v1/rooms")

    assert response.status_code == 429
    error = response.json()["error"]
    assert set(error) == {"code", "message", "timestamp"}
    assert error["code"] == "RATE_LIMIT_EXCEEDED"
    retry_after = int(response.headers["Retry-After"])
    assert 1 <= retry_after <= 60
    assert error["message"] == f"Trop de requêtes, réessayez dans {retry_after} secondes"


def test_budget_is_shared_by_all_routes(limited: TestClient) -> None:
    with limited as client:
        assert client.get("/api/v1/buildings").status_code == 200
        assert client.get("/api/v1/rooms").status_code == 200
        assert client.get("/api/v1/rooms/AMPHI-A").status_code == 200
        assert client.get("/api/v1/rooms/AMPHI-A/schedule").status_code == 429


def test_health_is_not_limited(limited: TestClient) -> None:
    with limited as client:
        for _ in range(5):
            assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/rooms").status_code == 200  # budget untouched


def test_docs_are_not_counted(limited: TestClient) -> None:
    with limited as client:
        for _ in range(5):
            assert client.get("/openapi.json").status_code == 200
        assert client.get("/api/v1/rooms").status_code == 200


def test_unknown_api_routes_are_counted(limited: TestClient) -> None:
    with limited as client:
        for _ in range(3):
            assert client.get("/api/v1/nope").status_code == 404
        assert client.get("/api/v1/rooms").status_code == 429


def test_limit_is_per_client() -> None:
    app = make_app(rate_limit="1/minute")
    with TestClient(app) as first, TestClient(app, client=("10.0.0.2", 1234)) as second:
        assert first.get("/api/v1/rooms").status_code == 200
        assert first.get("/api/v1/rooms").status_code == 429
        assert second.get("/api/v1/rooms").status_code == 200


def test_429_documented_in_openapi(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for path in ("/buildings", "/rooms", "/rooms/{code}", "/rooms/{code}/schedule"):
        assert "429" in paths[f"/api/v1{path}"]["get"]["responses"]
    assert "429" not in paths["/api/v1/health"]["get"]["responses"]


@pytest.mark.parametrize("value", ["", "lots", "100/fortnight"])
def test_invalid_rate_limit_setting(value: str) -> None:
    with pytest.raises(ValidationError, match="invalid rate limit"):
        Settings(_env_file=None, rate_limit=value)
