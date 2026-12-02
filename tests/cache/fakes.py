import asyncio
from collections.abc import Sequence
from datetime import datetime, timedelta

from app.domain.calendar import CalendarEvent
from app.providers import MockProvider


class FakeClock:
    def __init__(self, now: datetime):
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class Loader[T]:
    """Async loader returning (or raising) scripted results; optionally blocks on `gate`."""

    def __init__(self, *results: T | Exception, gate: asyncio.Event | None = None):
        self.results = list(results)
        self.calls = 0
        self.gate = gate

    async def __call__(self) -> T:
        self.calls += 1
        if self.gate is not None:
            await self.gate.wait()
        result = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if isinstance(result, Exception):
            raise result
        return result


class CountingMockProvider(MockProvider):
    list_events_calls = 0

    async def list_events(
        self, calendar_ids: Sequence[str], start: datetime, end: datetime
    ) -> dict[str, list[CalendarEvent]]:
        self.list_events_calls += 1
        return await super().list_events(calendar_ids, start, end)
