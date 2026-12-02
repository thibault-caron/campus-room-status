from fastapi.testclient import TestClient

from app import __version__
from app.config import Settings
from app.main import create_app


def make_client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None)))


def test_openapi_is_served() -> None:
    with make_client() as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["info"]["title"] == "Campus Room Status"
    assert spec["info"]["version"] == __version__


def test_swagger_ui_is_served() -> None:
    with make_client() as client:
        response = client.get("/docs")
    assert response.status_code == 200
    assert "swagger-ui" in response.text


def test_cache_is_warmed_up_at_startup() -> None:
    app = create_app(Settings(_env_file=None))
    with TestClient(app):
        data = app.state.data
        assert data.health["admin"].connected is True
        assert data.health["calendar"].connected is True
        assert data.last_sync is not None
