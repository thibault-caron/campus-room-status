"""Data provider interface: where buildings, rooms and events come from.

Two implementations: `MockProvider` (fixtures, no Google account) and `GoogleProvider`
(Admin SDK Directory + Calendar API). Both return domain objects; the cache layer only talks to
this interface.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal, Protocol

from app.domain.calendar import CalendarEvent
from app.domain.models import Building, Room

Source = Literal["admin", "calendar"]


class ProviderError(Exception):
    """Google (or the mock) could not answer. `source` tells which API failed (for /health)."""

    def __init__(self, source: Source, message: str):
        self.source: Source = source
        super().__init__(f"{source}: {message}")


class Provider(Protocol):
    async def list_buildings(self) -> list[Building]:
        """All buildings (Admin SDK). Raises ProviderError(source="admin")."""
        ...

    async def list_rooms(self) -> list[Room]:
        """All rooms, codes unique (Admin SDK). Raises ProviderError(source="admin")."""
        ...

    async def list_events(
        self, calendar_ids: Sequence[str], start: datetime, end: datetime
    ) -> dict[str, list[CalendarEvent]]:
        """Events overlapping `[start, end)` for each calendar id (Calendar API), including
        cancelled/declined ones. Every requested id is a key. Raises
        ProviderError(source="calendar").
        """
        ...
