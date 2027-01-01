from fastapi.testclient import TestClient

from tests.api.conftest import make_app

ORIGIN = "https://screens.campus.example"
ROOMS = "/api/v1/rooms"


def test_any_origin_is_allowed_by_default(client: TestClient) -> None:
    response = client.get(ROOMS, headers={"Origin": ORIGIN})
    assert response.headers["access-control-allow-origin"] == "*"


def test_only_listed_origins_are_allowed() -> None:
    with TestClient(make_app(cors_origins=f"{ORIGIN}/, http://localhost:5173")) as client:
        allowed = client.get(ROOMS, headers={"Origin": ORIGIN})
        other = client.get(ROOMS, headers={"Origin": "https://other.example"})
    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-origin" not in other.headers


def test_empty_setting_disables_cors() -> None:
    with TestClient(make_app(cors_origins="")) as client:
        response = client.get(ROOMS, headers={"Origin": ORIGIN})
    assert "access-control-allow-origin" not in response.headers


def test_browser_can_read_a_429_and_its_retry_after() -> None:
    with TestClient(make_app(rate_limit="1/minute")) as client:
        client.get(ROOMS)
        response = client.get(ROOMS, headers={"Origin": ORIGIN})
    assert response.status_code == 429
    assert response.headers["access-control-allow-origin"] == "*"
    assert response.headers["access-control-expose-headers"] == "Retry-After"


def test_only_get_is_allowed_cross_origin(client: TestClient) -> None:
    for method, expected in (("GET", 200), ("PUT", 400)):
        headers = {"Origin": ORIGIN, "Access-Control-Request-Method": method}
        assert client.options(ROOMS, headers=headers).status_code == expected
