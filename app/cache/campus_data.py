"""Campus data served from memory, refreshed from the provider (Google or mock).

Two levels (`04-cache-strategy.md`):

| Level      | Content                              | Source        | TTL                 |
|------------|--------------------------------------|---------------|---------------------|
| directory  | buildings + rooms                    | Admin SDK     | CACHE_ROOMS_TTL     |
| events     | events of today + tomorrow, all rooms | Calendar API  | CACHE_EVENTS_TTL    |

Plus, on demand, one entry per `/schedule` period outside that window (events TTL, LRU-bounded).

Statuses are **not** cached: they are computed per request from the cached events and `now`.
The two-day window lets `next_event` find tomorrow morning's first course in the evening.

`start()` warms the cache up and starts a periodic task refreshing expired levels in the
background, so requests normally never wait for Google.
"""

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app.cache.refreshing import Clock, KeyedRefreshingCache, RefreshingValue
from app.clock import now_utc
from app.config import Settings
from app.domain.calendar import CalendarEvent, local_day_bounds, today
from app.domain.models import Building, Room
from app.providers.base import Provider, Source

logger = logging.getLogger(__name__)

WINDOW_DAYS = 2  # today + tomorrow
SCHEDULE_CACHE_SIZE = 256
REFRESH_TICK_SECONDS = 10.0


@dataclass(frozen=True)
class Directory:
    buildings: Sequence[Building]
    rooms: Sequence[Room]
    _rooms_by_code: Mapping[str, Room] = field(init=False, repr=False)
    _buildings_by_id: Mapping[str, Building] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_rooms_by_code", {r.code.casefold(): r for r in self.rooms})
        object.__setattr__(self, "_buildings_by_id", {b.id: b for b in self.buildings})

    def room(self, code: str) -> Room | None:
        """Case-insensitive lookup (decision Q1)."""
        return self._rooms_by_code.get(code.casefold())

    def building(self, building_id: str | None) -> Building | None:
        return None if building_id is None else self._buildings_by_id.get(building_id)


@dataclass(frozen=True)
class EventsWindow:
    day: date  # campus day the window starts on
    start: datetime
    end: datetime
    events: Mapping[str, list[CalendarEvent]]  # by calendar id

    def covers(self, start: datetime, end: datetime) -> bool:
        return self.start <= start and end <= self.end

    def for_calendar(self, calendar_id: str) -> list[CalendarEvent]:
        return self.events.get(calendar_id, [])


@dataclass
class SourceHealth:
    connected: bool | None = None  # None: never called yet
    last_success: datetime | None = None
    last_failure: datetime | None = None
    last_error: str | None = None
    last_latency_ms: int | None = None


class CampusData:
    def __init__(self, provider: Provider, settings: Settings, clock: Clock = now_utc):
        self._provider = provider
        self._tz = settings.tz
        self._clock = clock
        events_ttl = timedelta(seconds=settings.cache_events_ttl)
        retry_delay = timedelta(seconds=settings.cache_retry_delay)
        self.health: dict[Source, SourceHealth] = {
            "admin": SourceHealth(),
            "calendar": SourceHealth(),
        }
        self._directory = RefreshingValue(
            "directory",
            self._load_directory,
            ttl=timedelta(seconds=settings.cache_rooms_ttl),
            retry_delay=retry_delay,
            clock=clock,
        )
        self._window = RefreshingValue(
            "events",
            self._load_window,
            ttl=events_ttl,
            retry_delay=retry_delay,
            clock=clock,
            expired=lambda window, now: window.day != today(now, self._tz),
            # After an outage longer than the window, no event is known for now: answering
            # "available" everywhere would be wrong.
            usable=lambda window, now: window.start <= now < window.end,
        )
        self._schedules: KeyedRefreshingCache[tuple[str, datetime, datetime], list[CalendarEvent]]
        self._schedules = KeyedRefreshingCache(
            "schedule",
            ttl=events_ttl,
            retry_delay=retry_delay,
            clock=clock,
            max_entries=SCHEDULE_CACHE_SIZE,
        )
        self._refresher: asyncio.Task[None] | None = None

    # --- lifecycle --------------------------------------------------------------------------

    async def start(self) -> None:
        """Warm up (failures are logged, not fatal) and start the background refresher."""
        await self.refresh_stale()
        self._refresher = asyncio.create_task(self._refresh_loop(), name="cache-refresher")

    async def stop(self) -> None:
        if self._refresher is not None:
            self._refresher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._refresher
            self._refresher = None

    async def refresh_stale(self) -> None:
        """Refresh every expired level, directory first (events need the room list)."""
        await self._directory.refresh_if_stale()
        await self._window.refresh_if_stale()

    async def refresh_now(self) -> None:
        """Refresh both levels whatever their age or last failure. Failures are logged."""
        await self._directory.refresh()
        await self._window.refresh()

    async def _refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(REFRESH_TICK_SECONDS)
            await self.refresh_stale()

    # --- reading (raise GoogleUnavailable only when nothing is cached) ----------------------

    async def directory(self) -> Directory:
        return await self._directory.get()

    async def events_window(self) -> EventsWindow:
        return await self._window.get()

    async def room_events(self, room: Room, start: datetime, end: datetime) -> list[CalendarEvent]:
        """Events of `room` overlapping `[start, end)` (including cancelled/declined ones)."""
        window = self._window.peek()
        if window is not None and window.covers(start, end):
            return [e for e in window.for_calendar(room.calendar_id) if e.overlaps(start, end)]

        async def load() -> list[CalendarEvent]:
            events = await self._call(
                "calendar", self._provider.list_events([room.calendar_id], start, end)
            )
            return events.get(room.calendar_id, [])

        return await self._schedules.get((room.calendar_id, start, end), load)

    @property
    def has_data(self) -> bool:
        """Both levels are cached (fresh or stale) and cover now: live endpoints can answer."""
        return self._directory.peek() is not None and self._window.peek() is not None

    @property
    def last_sync(self) -> datetime | None:
        """When the events (the live data) were last fetched successfully."""
        return self._window.fetched_at

    # --- loaders ----------------------------------------------------------------------------

    async def _load_directory(self) -> Directory:
        buildings = await self._call("admin", self._provider.list_buildings())
        rooms = await self._call("admin", self._provider.list_rooms())
        logger.info("Directory loaded: %d buildings, %d rooms", len(buildings), len(rooms))
        return Directory(buildings=tuple(buildings), rooms=tuple(rooms))

    async def _load_window(self) -> EventsWindow:
        directory = await self._directory.get()
        day = today(self._clock(), self._tz)
        start = local_day_bounds(day, self._tz)[0]
        end = local_day_bounds(day + timedelta(days=WINDOW_DAYS - 1), self._tz)[1]
        events = await self._call(
            "calendar",
            self._provider.list_events([r.calendar_id for r in directory.rooms], start, end),
        )
        return EventsWindow(day=day, start=start, end=end, events=events)

    async def _call[T](self, source: Source, call: Awaitable[T]) -> T:
        """Await a provider call, recording connectivity and latency for /health."""
        health = self.health[source]
        started = time.perf_counter()
        try:
            result = await call
        except Exception as exc:
            health.connected = False
            health.last_failure = self._clock()
            health.last_error = str(exc)
            raise
        health.connected = True
        health.last_success = self._clock()
        health.last_latency_ms = round((time.perf_counter() - started) * 1000)
        return result
