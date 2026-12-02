"""Internal calendar model and time helpers.

All intervals are half-open `[start, end)` (decision Q5 in `08-open-questions.md`): an event
ending at 11:00 and another starting at 11:00 neither overlap nor leave a gap.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

PRIVATE_EVENT_TITLE = "Réservé"


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    """An event on a room calendar, as normalized by a provider.

    `start`/`end` are timezone-aware. `cancelled` and `declined` events are kept so the rules
    (not each provider) decide what counts: neither occupies the room.
    """

    title: str
    start: datetime
    end: datetime
    organizer: str
    cancelled: bool = False
    declined: bool = False  # the room declined the invitation (e.g. double booking)

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("CalendarEvent datetimes must be timezone-aware")

    @property
    def is_active(self) -> bool:
        """Occupies the room: not cancelled, not declined, and not empty."""
        return not self.cancelled and not self.declined and self.end > self.start

    def is_ongoing(self, now: datetime) -> bool:
        return self.start <= now < self.end

    def overlaps(self, start: datetime, end: datetime) -> bool:
        return self.start < end and self.end > start


# --- Normalization helpers for providers --------------------------------------------------


def event_title(summary: str | None, *, private: bool = False) -> str:
    """Title shown on screens. Private or untitled events become "Réservé" (Q14)."""
    if private or not summary or not summary.strip():
        return PRIVATE_EVENT_TITLE
    return summary.strip()


def organizer_name(display_name: str | None, email: str | None) -> str:
    """Organizer display name, falling back to the email, then to "" (Q14)."""
    for candidate in (display_name, email):
        if candidate and candidate.strip():
            return candidate.strip()
    return ""


def local_day_bounds(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """`[day 00:00, day+1 00:00)` in campus time, as UTC. Handles 23 h / 25 h DST days."""
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
    return start.astimezone(UTC), end.astimezone(UTC)


def period_bounds(start_day: date, end_day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """`[start_day 00:00, end_day 00:00)` in campus time, as UTC. `end_day` is exclusive (Q5)."""
    return local_day_bounds(start_day, tz)[0], local_day_bounds(end_day, tz)[0]


def all_day_bounds(start_day: date, end_day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Bounds of an all-day event (Q15). Google's `end.date` is already exclusive."""
    return period_bounds(start_day, end_day, tz)


def today(now: datetime, tz: ZoneInfo) -> date:
    return now.astimezone(tz).date()


def events_between(
    events: Iterable[CalendarEvent], start: datetime, end: datetime
) -> list[CalendarEvent]:
    """Active events overlapping `[start, end)`, chronological."""
    return sorted(
        (e for e in events if e.is_active and e.overlaps(start, end)),
        key=lambda e: (e.start, e.end),
    )
