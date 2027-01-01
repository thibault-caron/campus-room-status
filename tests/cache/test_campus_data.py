import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.cache import CampusData
from app.cache import campus_data as campus_data_module
from app.config import Settings
from app.domain.calendar import local_day_bounds
from app.errors import GoogleUnavailable
from tests.cache.fakes import CountingMockProvider, FakeClock

pytestmark = pytest.mark.anyio

PARIS = ZoneInfo("Europe/Paris")
NOW = datetime(2025, 1, 23, 14, 30, tzinfo=PARIS)  # Thursday
SETTINGS = Settings(_env_file=None, cache_events_ttl=120, cache_retry_delay=30)
AMPHI_A = "c_amphi-a@resource.calendar.google.com"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture
def provider() -> CountingMockProvider:
    return CountingMockProvider(SETTINGS, anchor=NOW)


@pytest.fixture
async def data(provider: CountingMockProvider, clock: FakeClock) -> AsyncIterator[CampusData]:
    campus = CampusData(provider, SETTINGS, clock=clock)
    await campus.start()
    yield campus
    await campus.stop()


async def test_warm_up_loads_both_levels(data: CampusData, provider: CountingMockProvider) -> None:
    directory = await data.directory()
    window = await data.events_window()
    assert len(directory.rooms) == 8
    assert set(window.events) == {r.calendar_id for r in directory.rooms}
    assert provider.list_events_calls == 1
    assert data.last_sync == NOW
    for source in ("admin", "calendar"):
        health = data.health[source]
        assert health.connected is True
        assert health.last_success == NOW
        assert health.last_latency_ms is not None


async def test_window_is_today_and_tomorrow(data: CampusData) -> None:
    window = await data.events_window()
    assert window.day == NOW.date()
    assert window.start == local_day_bounds(NOW.date(), PARIS)[0]
    assert window.end == local_day_bounds(NOW.date() + timedelta(days=1), PARIS)[1]
    tomorrow_events = [
        e for e in window.for_calendar(AMPHI_A) if e.start > window.start + timedelta(days=1)
    ]
    assert tomorrow_events  # Friday timetable: lets next_event look past midnight


async def test_directory_lookups(data: CampusData) -> None:
    directory = await data.directory()
    room = directory.room("amphi-a")
    assert room is not None and room.code == "AMPHI-A"
    assert directory.room("NOPE") is None
    building = directory.building("BAT-A")
    assert building is not None and building.name == "Bâtiment A - Informatique"
    assert directory.building(None) is None


async def test_google_outage_serves_stale_data(
    data: CampusData, provider: CountingMockProvider, clock: FakeClock
) -> None:
    before = await data.events_window()
    provider.fail_calendar = True
    clock.advance(seconds=120)

    assert await data.events_window() is before  # served immediately, refresh in background
    await data.refresh_stale()
    assert await data.events_window() is before
    calendar = data.health["calendar"]
    assert calendar.connected is False
    assert calendar.last_error == "calendar: simulated Calendar API outage (mock)"
    assert data.last_sync == NOW  # still the last *successful* sync
    assert data.health["admin"].connected is True

    provider.fail_calendar = False
    clock.advance(seconds=30)  # retry delay elapsed
    await data.refresh_stale()
    assert await data.events_window() is not before
    assert data.health["calendar"].connected is True
    assert data.last_sync == clock()


async def test_startup_without_google_then_503(clock: FakeClock) -> None:
    provider = CountingMockProvider(Settings(_env_file=None, mock_fail_admin=True), anchor=NOW)
    data = CampusData(provider, SETTINGS, clock=clock)
    await data.start()  # does not raise: the API must still start
    try:
        with pytest.raises(GoogleUnavailable):
            await data.directory()
        with pytest.raises(GoogleUnavailable):
            await data.events_window()
        assert data.health["admin"].connected is False
        assert data.health["calendar"].connected is None  # never reached
        assert data.last_sync is None
    finally:
        await data.stop()


async def test_new_day_triggers_refresh_before_ttl(
    clock: FakeClock, provider: CountingMockProvider
) -> None:
    clock.now = datetime(2025, 1, 23, 23, 59, 30, tzinfo=PARIS)
    data = CampusData(provider, SETTINGS, clock=clock)
    await data.start()
    try:
        clock.advance(seconds=60)  # 00:00:30, well within the 120 s TTL
        stale = await data.events_window()
        assert stale.day == NOW.date()  # yesterday's window is served meanwhile
        await data.refresh_stale()
        assert (await data.events_window()).day == NOW.date() + timedelta(days=1)
    finally:
        await data.stop()


async def test_outage_longer_than_the_window(
    data: CampusData, provider: CountingMockProvider, clock: FakeClock
) -> None:
    provider.fail_calendar = True
    clock.now = datetime(2025, 1, 24, 23, 59, tzinfo=PARIS)  # last minute covered
    await data.refresh_stale()
    assert data.has_data
    assert (await data.events_window()).day == NOW.date()

    clock.now = datetime(2025, 1, 25, 0, 0, tzinfo=PARIS)  # nothing known about this day
    await data.refresh_stale()
    assert not data.has_data
    with pytest.raises(GoogleUnavailable):
        await data.events_window()
    assert data.last_sync == NOW

    provider.fail_calendar = False
    clock.advance(seconds=30)  # retry delay elapsed: the request itself waits for fresh data
    assert (await data.events_window()).day == clock().date()
    assert data.has_data


async def test_room_events_inside_window_need_no_call(
    data: CampusData, provider: CountingMockProvider
) -> None:
    room = (await data.directory()).room("AMPHI-A")
    assert room is not None
    start, end = local_day_bounds(NOW.date(), PARIS)
    events = await data.room_events(room, start, end)
    assert [e.title for e in events] == ["Cours Architecture Logicielle", "Cours Base de données"]
    assert provider.list_events_calls == 1  # only the warm-up


async def test_room_events_outside_window_are_cached(
    data: CampusData, provider: CountingMockProvider
) -> None:
    room = (await data.directory()).room("AMPHI-A")
    assert room is not None
    start, end = local_day_bounds(NOW.date() + timedelta(days=7), PARIS)
    first = await data.room_events(room, start, end)
    second = await data.room_events(room, start, end)
    assert first == second
    assert first  # next Thursday's timetable
    assert provider.list_events_calls == 2  # warm-up + one fetch


async def test_background_refresher(
    data: CampusData,
    provider: CountingMockProvider,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await data.stop()
    monkeypatch.setattr(campus_data_module, "REFRESH_TICK_SECONDS", 0.01)
    await data.start()
    calls = provider.list_events_calls
    clock.advance(seconds=120)
    for _ in range(100):
        await asyncio.sleep(0.01)
        if provider.list_events_calls > calls:
            break
    assert provider.list_events_calls == calls + 1
    assert data.last_sync == clock()
