"""Generic stale-while-revalidate value.

`RefreshingValue.get()`:

- no value yet       -> load now and wait (one shared load for concurrent callers);
                        on failure raise `GoogleUnavailable` (-> 503);
- value still fresh  -> return it;
- value stale        -> return it **immediately** and refresh in the background;
                        if the refresh fails the stale value keeps being served;
- value unusable     -> same as no value yet (too old to be served, see `usable`).

After a failure, no new attempt is made before `retry_delay`, so a Google outage does not turn
every request into a Google call.
"""

import asyncio
import contextlib
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from datetime import datetime, timedelta

from app.errors import GoogleUnavailable
from app.providers.base import ProviderError

logger = logging.getLogger(__name__)

Clock = Callable[[], datetime]


def _consume_exception(task: asyncio.Task[object]) -> None:
    """Background refreshes report failures through logs; mark their exception as retrieved."""
    if not task.cancelled():
        task.exception()


class RefreshingValue[T]:
    def __init__(
        self,
        name: str,
        loader: Callable[[], Awaitable[T]],
        *,
        ttl: timedelta,
        retry_delay: timedelta,
        clock: Clock,
        expired: Callable[[T, datetime], bool] | None = None,
        usable: Callable[[T, datetime], bool] | None = None,
    ):
        """`expired(value, now)` adds a staleness rule on top of the TTL (e.g. "day changed").

        `usable(value, now)` tells whether a stale value may still be served (default: always).
        """
        self.name = name
        self._loader = loader
        self._ttl = ttl
        self._retry_delay = retry_delay
        self._clock = clock
        self._expired = expired
        self._usable = usable
        self._entry: tuple[T, datetime] | None = None
        self._last_failure: datetime | None = None
        self._task: asyncio.Task[T] | None = None

    # --- reading ----------------------------------------------------------------------------

    def peek(self) -> T | None:
        """Cached value (fresh or stale, but usable) without triggering anything."""
        if self._entry is None:
            return None
        value = self._entry[0]
        if self._usable is not None and not self._usable(value, self._clock()):
            return None
        return value

    @property
    def fetched_at(self) -> datetime | None:
        return None if self._entry is None else self._entry[1]

    def is_stale(self, now: datetime) -> bool:
        if self._entry is None:
            return True
        value, fetched_at = self._entry
        return now - fetched_at >= self._ttl or (
            self._expired is not None and self._expired(value, now)
        )

    async def get(self) -> T:
        now = self._clock()
        value = self.peek()
        if value is None:
            if not self._may_retry(now):
                raise GoogleUnavailable()
            try:
                return await asyncio.shield(self._shared_refresh())
            except Exception as exc:
                raise GoogleUnavailable() from exc
        if self.is_stale(now) and self._may_retry(now):
            self._shared_refresh().add_done_callback(_consume_exception)
        return value

    # --- refreshing -------------------------------------------------------------------------

    async def refresh_if_stale(self) -> None:
        """Used by the periodic refresher. Never raises (failures are logged)."""
        now = self._clock()
        if self.is_stale(now) and self._may_retry(now):
            await self._refresh_quietly()

    async def refresh(self) -> None:
        """Load again now, ignoring TTL and retry delay. Never raises (failures are logged)."""
        await self.wait_idle()  # an in-flight load may have started before the caller's change
        await self._refresh_quietly()

    async def _refresh_quietly(self) -> None:
        with contextlib.suppress(Exception):  # already logged in _run
            await asyncio.shield(self._shared_refresh())

    async def wait_idle(self) -> None:
        """Wait for an in-flight refresh, if any (tests, shutdown)."""
        if self._task is not None:
            await asyncio.wait([self._task])

    def _may_retry(self, now: datetime) -> bool:
        return self._last_failure is None or now - self._last_failure >= self._retry_delay

    def _shared_refresh(self) -> asyncio.Task[T]:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name=f"refresh:{self.name}")
        return self._task

    async def _run(self) -> T:
        try:
            value = await self._loader()
        except ProviderError as exc:
            self._last_failure = self._clock()
            logger.warning("Refresh of %s failed: %s", self.name, exc)
            raise
        except Exception:
            self._last_failure = self._clock()
            logger.exception("Refresh of %s failed unexpectedly", self.name)
            raise
        else:
            self._entry = (value, self._clock())
            self._last_failure = None
            return value
        finally:
            self._task = None


class KeyedRefreshingCache[K: Hashable, T]:
    """A bounded (LRU) set of `RefreshingValue`s, one per key, created on first use."""

    def __init__(
        self,
        name: str,
        *,
        ttl: timedelta,
        retry_delay: timedelta,
        clock: Clock,
        max_entries: int,
    ):
        self.name = name
        self._ttl = ttl
        self._retry_delay = retry_delay
        self._clock = clock
        self._max_entries = max_entries
        self._values: OrderedDict[K, RefreshingValue[T]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._values)

    async def get(self, key: K, loader: Callable[[], Awaitable[T]]) -> T:
        value = self._values.get(key)
        if value is None:
            value = RefreshingValue(
                f"{self.name}[{key}]",
                loader,
                ttl=self._ttl,
                retry_delay=self._retry_delay,
                clock=self._clock,
            )
            self._values[key] = value
            while len(self._values) > self._max_entries:
                self._values.popitem(last=False)
        self._values.move_to_end(key)
        return await value.get()
