import asyncio
import logging
from datetime import UTC, datetime, timedelta

import pytest

from app.cache import KeyedRefreshingCache, RefreshingValue
from app.errors import GoogleUnavailable
from app.providers import ProviderError
from tests.cache.fakes import FakeClock, Loader

pytestmark = pytest.mark.anyio

TTL = timedelta(seconds=120)
RETRY = timedelta(seconds=30)
DOWN = ProviderError("calendar", "down")


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2025, 1, 23, 14, 30, tzinfo=UTC))


def make(loader: Loader[str], clock: FakeClock, **kwargs: object) -> RefreshingValue[str]:
    return RefreshingValue("test", loader, ttl=TTL, retry_delay=RETRY, clock=clock, **kwargs)  # type: ignore[arg-type]


async def test_first_get_loads_then_serves_from_cache(clock: FakeClock) -> None:
    loader = Loader("v1", "v2")
    value = make(loader, clock)
    assert await value.get() == "v1"
    clock.advance(seconds=119)
    assert await value.get() == "v1"
    assert loader.calls == 1
    assert value.fetched_at == datetime(2025, 1, 23, 14, 30, tzinfo=UTC)


async def test_stale_value_is_served_while_refreshing_in_background(clock: FakeClock) -> None:
    gate = asyncio.Event()
    loader = Loader("v1", "v2")
    value = make(loader, clock)
    await value.get()

    loader.gate = gate
    clock.advance(seconds=120)
    assert await value.get() == "v1"  # does not wait for the refresh
    assert await value.get() == "v1"
    gate.set()
    await value.wait_idle()
    assert await value.get() == "v2"
    assert loader.calls == 2  # one shared refresh for both stale reads


async def test_concurrent_first_reads_share_one_load(clock: FakeClock) -> None:
    gate = asyncio.Event()
    loader = Loader("v1", gate=gate)
    value = make(loader, clock)
    reads = [asyncio.create_task(value.get()) for _ in range(5)]
    await asyncio.sleep(0)
    gate.set()
    assert await asyncio.gather(*reads) == ["v1"] * 5
    assert loader.calls == 1


async def test_nothing_cached_and_source_down_raises_503(clock: FakeClock) -> None:
    loader: Loader[str] = Loader(DOWN, "v1")
    value = make(loader, clock)
    with pytest.raises(GoogleUnavailable):
        await value.get()

    clock.advance(seconds=29)  # within retry delay: fail fast, no new call
    with pytest.raises(GoogleUnavailable):
        await value.get()
    assert loader.calls == 1

    clock.advance(seconds=1)
    assert await value.get() == "v1"


async def test_stale_value_survives_failures_with_retry_delay(clock: FakeClock) -> None:
    loader: Loader[str] = Loader("v1", DOWN, DOWN, "v2")
    value = make(loader, clock)
    await value.get()

    clock.advance(seconds=120)
    assert await value.get() == "v1"
    await value.wait_idle()  # refresh #1 fails
    clock.advance(seconds=10)
    assert await value.get() == "v1"  # no retry yet
    await value.wait_idle()
    assert loader.calls == 2

    clock.advance(seconds=20)
    assert await value.get() == "v1"
    await value.wait_idle()  # refresh #2 fails
    clock.advance(seconds=30)
    assert await value.get() == "v1"
    await value.wait_idle()  # refresh #3 succeeds
    assert await value.get() == "v2"
    assert loader.calls == 4


async def test_unexpected_errors_are_logged_and_stale_value_kept(
    clock: FakeClock, caplog: pytest.LogCaptureFixture
) -> None:
    loader: Loader[str] = Loader("v1", KeyError("resourceName"))
    value = make(loader, clock)
    await value.get()
    clock.advance(seconds=120)
    with caplog.at_level(logging.ERROR):
        assert await value.get() == "v1"
        await value.wait_idle()
    assert "Refresh of test failed unexpectedly" in caplog.text


async def test_extra_expiry_rule(clock: FakeClock) -> None:
    loader = Loader("v1", "v2")
    value = make(loader, clock, expired=lambda v, now: now.hour >= 15)
    await value.get()
    clock.advance(minutes=1)
    assert not value.is_stale(clock())
    clock.now = clock.now.replace(hour=15)
    assert value.is_stale(clock())


async def test_refresh_if_stale_never_raises(clock: FakeClock) -> None:
    loader: Loader[str] = Loader(DOWN)
    value = make(loader, clock)
    await value.refresh_if_stale()
    assert value.peek() is None
    await value.refresh_if_stale()  # within retry delay: no call
    assert loader.calls == 1


async def test_keyed_cache_is_lru_bounded(clock: FakeClock) -> None:
    cache: KeyedRefreshingCache[str, str] = KeyedRefreshingCache(
        "k", ttl=TTL, retry_delay=RETRY, clock=clock, max_entries=2
    )
    loaders = {key: Loader(f"value-{key}") for key in "abc"}
    assert await cache.get("a", loaders["a"]) == "value-a"
    await cache.get("b", loaders["b"])
    await cache.get("a", loaders["a"])  # "a" becomes most recent
    await cache.get("c", loaders["c"])  # evicts "b"
    assert len(cache) == 2
    await cache.get("a", loaders["a"])
    await cache.get("b", loaders["b"])
    assert (loaders["a"].calls, loaders["b"].calls) == (1, 2)
