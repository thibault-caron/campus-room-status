"""Room status rules (`05-status-rules.md`, decisions Q2 and Q5 in `08-open-questions.md`).

Priority: maintenance > occupied > upcoming > available.

- occupied:    an active event is ongoing (`start <= now < end`).
- maintenance: an ongoing event's title contains a maintenance keyword (whole word,
               case- and accent-insensitive).
- upcoming:    nothing ongoing and the next event starts in less than the threshold.
- available:   otherwise.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.config import Settings
from app.domain.calendar import CalendarEvent
from app.schemas.common import RoomStatus


def _fold(text: str) -> str:
    """Lowercase and strip accents: "Maintenance Électrique" -> "maintenance electrique"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@dataclass(frozen=True, slots=True)
class RoomState:
    status: RoomStatus
    current_event: CalendarEvent | None
    next_event: CalendarEvent | None


@dataclass(frozen=True)
class StatusRules:
    upcoming_threshold: timedelta
    maintenance_keywords: Sequence[str]
    _maintenance_re: re.Pattern[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        words = [re.escape(_fold(k.strip())) for k in self.maintenance_keywords if k.strip()]
        if not words:
            raise ValueError("at least one maintenance keyword is required")
        # frozen dataclass: set the derived field through object.__setattr__
        object.__setattr__(self, "_maintenance_re", re.compile(rf"\b(?:{'|'.join(words)})\b"))

    @classmethod
    def from_settings(cls, settings: Settings) -> "StatusRules":
        return cls(
            upcoming_threshold=timedelta(minutes=settings.upcoming_threshold_minutes),
            maintenance_keywords=settings.maintenance_keywords,
        )

    def is_maintenance(self, event: CalendarEvent) -> bool:
        return self._maintenance_re.search(_fold(event.title)) is not None

    def evaluate(self, events: Iterable[CalendarEvent], now: datetime) -> RoomState:
        """Status of one room at `now`, from the events of its calendar (any order)."""
        active = sorted((e for e in events if e.is_active), key=lambda e: (e.start, e.end))
        ongoing = [e for e in active if e.is_ongoing(now)]
        next_event = next((e for e in active if e.start > now), None)

        maintenance = next((e for e in ongoing if self.is_maintenance(e)), None)
        if maintenance is not None:
            return RoomState(RoomStatus.MAINTENANCE, maintenance, next_event)
        if ongoing:
            return RoomState(RoomStatus.OCCUPIED, ongoing[0], next_event)
        if next_event is not None and next_event.start - now < self.upcoming_threshold:
            return RoomState(RoomStatus.UPCOMING, None, next_event)
        return RoomState(RoomStatus.AVAILABLE, None, next_event)
