from collections.abc import AsyncIterator
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import __version__
from app.api.health import health_report
from app.cache import CampusData
from app.config import Settings
from app.providers import MockProvider
from tests.api.conftest import make_app
from tests.cache.fakes import FakeClock

PARIS = ZoneInfo("Europe/Paris")
NOW = datetime(2025, 1, 23, 14, 30, tzinfo=PARIS)
SETTINGS = Settings(_env_file=None, cache_events_ttl=120, cache_retry_delay=30)


# --- HTTP ------------------------------------------------------------------------------------


def test_healthy_on_mock(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "status",
        "version",
        "google_admin_api_connected",
        "google_calendar_api_connected",
        "last_sync",
        "response_time_ms",
    }
    assert body["status"] == "healthy"
    assert body["version"] == __version__
    assert body["google_admin_api_connected"] is True
    assert body["google_calendar_api_connected"] is True
    assert body["last_sync"].endswith("Z")
    assert body["response_time_ms"] >= 0
    assert "timestamp" not in body  # the contract has none on /health


@pytest.mark.parametrize(
    ("switches", "admin", "calendar"),
    [
        ({"mock_fail_admin": True}, False, False),  # calendar never reached
        ({"mock_fail_calendar": True}, True, False),
        ({"mock_fail_admin": True, "mock_fail_calendar": True}, False, False),
    ],
)
def test_unhealthy_when_google_down_at_startup(
    switches: dict[str, bool], admin: bool, calendar: bool
) -> None:
    with TestClient(make_app(**switches)) as client:
        response = client.get("/api/v1/health")
        assert client.get("/api/v1/rooms").status_code == 503
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unhealthy"
    assert body["google_admin_api_connected"] is admin
    assert body["google_calendar_api_connected"] is calendar
    assert body["last_sync"] is None


def test_health_in_openapi(client: TestClient) -> None:
    operation = client.get("/openapi.json").json()["paths"]["/api/v1/health"]["get"]
    assert set(operation["responses"]) >= {"200", "503"}


# --- Degraded mode (fake clock to make the cache expire) -------------------------------------


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture
def provider() -> MockProvider:
    return MockProvider(SETTINGS, anchor=NOW)


@pytest.fixture
async def data(provider: MockProvider, clock: FakeClock) -> AsyncIterator[CampusData]:
    campus = CampusData(provider, SETTINGS, clock=clock)
    await campus.start()
    yield campus
    await campus.stop()


@pytest.mark.anyio
async def test_degraded_then_recovered(
    data: CampusData, provider: MockProvider, clock: FakeClock
) -> None:
    assert health_report(data).status == "healthy"

    provider.fail_calendar = True
    clock.advance(seconds=120)  # events expired -> refresh fails
    await data.refresh_stale()
    report = health_report(data)
    assert report.status == "degraded"
    assert report.google_admin_api_connected is True
    assert report.google_calendar_api_connected is False
    assert report.last_sync == NOW  # last *successful* sync
    assert (await data.events_window()) is not None  # stale data still served

    provider.fail_calendar = False
    clock.advance(seconds=30)  # retry delay elapsed
    await data.refresh_stale()
    report = health_report(data)
    assert report.status == "healthy"
    assert report.last_sync == clock()


@pytest.mark.anyio
async def test_unhealthy_when_the_outage_outlasts_the_cached_days(
    data: CampusData, provider: MockProvider, clock: FakeClock
) -> None:
    provider.fail_calendar = True
    clock.advance(days=2)
    await data.refresh_stale()
    report = health_report(data)
    assert report.status == "unhealthy"
    assert report.last_sync == NOW


@pytest.mark.anyio
async def test_degraded_when_admin_down(
    data: CampusData, provider: MockProvider, clock: FakeClock
) -> None:
    provider.fail_admin = True
    clock.advance(seconds=SETTINGS.cache_rooms_ttl)  # directory expired -> refresh fails
    await data.refresh_stale()
    report = health_report(data)
    assert report.status == "degraded"
    assert report.google_admin_api_connected is False
    assert report.google_calendar_api_connected is True  # events still refreshed
