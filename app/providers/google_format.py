"""Conversion of Google API JSON (Admin SDK Directory, Calendar v3) into domain objects.

Shared by `GoogleProvider` and `MockProvider` (whose fixtures use the same JSON format), so the
mapping rules of `08-open-questions.md` are written and tested once.
"""

import logging
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.domain.calendar import CalendarEvent, all_day_bounds, event_title, organizer_name
from app.domain.models import Building, Room

logger = logging.getLogger(__name__)

Json = Mapping[str, Any]

PRIVATE_VISIBILITIES = {"private", "confidential"}


# --- Admin SDK: resources.buildings -------------------------------------------------------


def format_address(address: Json | None) -> str:
    """Google PostalAddress -> one line: "10 rue de l'Innovation, 69000 Lyon"."""
    if not address:
        return ""
    lines = [line.strip() for line in address.get("addressLines", []) if line.strip()]
    city = " ".join(
        part for part in (address.get("postalCode", ""), address.get("locality", "")) if part
    )
    return ", ".join([*lines, *([city] if city else [])])


def building_from_google(raw: Json) -> Building:
    building_id = raw["buildingId"]
    return Building(
        id=building_id,
        name=raw.get("buildingName") or building_id,
        address=format_address(raw.get("address")),
        floors=tuple(raw.get("floorNames", [])),
    )


def buildings_from_google(items: Iterable[Json]) -> list[Building]:
    return sorted((building_from_google(raw) for raw in items), key=lambda b: b.id)


# --- Admin SDK: resources.calendars -------------------------------------------------------


ROOM_CATEGORY = "CONFERENCE_ROOM"


def room_from_google(raw: Json) -> Room | None:
    """One calendar resource -> Room, or None when it is not an exposable room.

    Only `CONFERENCE_ROOM` resources are rooms; `OTHER` (bikes, projectors...) and legacy
    `CATEGORY_UNKNOWN` resources are ignored.
    """
    if raw.get("resourceCategory") != ROOM_CATEGORY:
        logger.debug("Skipping resource %s: not a CONFERENCE_ROOM", raw.get("resourceId"))
        return None
    code = (raw.get("resourceName") or "").strip()
    calendar_id = raw.get("resourceEmail")
    if not code or not calendar_id:
        logger.warning(
            "Skipping resource %s: no resourceName or resourceEmail", raw.get("resourceId")
        )
        return None
    description = (raw.get("userVisibleDescription") or "").strip()
    return Room(
        code=code,
        name=description.splitlines()[0].strip() if description else code,
        building_id=raw.get("buildingId") or None,
        floor=raw.get("floorName") or None,
        capacity=max(int(raw.get("capacity") or 0), 0),
        type=raw.get("resourceType") or raw.get("resourceCategory") or "",
        calendar_id=calendar_id,
        resource_id=str(raw.get("resourceId", "")),
    )


def rooms_from_google(items: Iterable[Json]) -> list[Room]:
    """All exposable rooms, codes unique (case-insensitive), sorted by code.

    Google does not enforce unique resourceName: on duplicates the smallest resourceId wins and
    a warning is logged (decision Q1).
    """
    rooms = [room for raw in items if (room := room_from_google(raw)) is not None]
    rooms.sort(key=lambda r: (r.code.casefold(), r.resource_id))
    unique: dict[str, Room] = {}
    for room in rooms:
        kept = unique.setdefault(room.code.casefold(), room)
        if kept is not room:
            logger.warning(
                "Duplicate room code %r: keeping resource %s, ignoring %s",
                room.code,
                kept.resource_id,
                room.resource_id,
            )
    return list(unique.values())


# --- Calendar v3: events ------------------------------------------------------------------


def _bound(raw: Json) -> datetime | date:
    if "dateTime" in raw:
        return datetime.fromisoformat(raw["dateTime"])
    return date.fromisoformat(raw["date"])


def event_from_google(raw: Json, calendar_id: str, tz: ZoneInfo) -> CalendarEvent:
    """One Calendar `Event` resource read from the room calendar `calendar_id`."""
    start, end = _bound(raw["start"]), _bound(raw["end"])
    if isinstance(start, datetime) and isinstance(end, datetime):
        start_dt, end_dt = start, end
    else:  # all-day event (Q15)
        start_day = start.date() if isinstance(start, datetime) else start
        end_day = end.date() if isinstance(end, datetime) else end
        start_dt, end_dt = all_day_bounds(start_day, end_day, tz)

    room_attendee: Json = next(
        (
            a
            for a in raw.get("attendees", [])
            if a.get("email", "").casefold() == calendar_id.casefold()
        ),
        {},
    )
    organizer = raw.get("organizer", {})
    return CalendarEvent(
        title=event_title(
            raw.get("summary"), private=raw.get("visibility") in PRIVATE_VISIBILITIES
        ),
        start=start_dt,
        end=end_dt,
        organizer=organizer_name(organizer.get("displayName"), organizer.get("email")),
        cancelled=raw.get("status") == "cancelled",
        declined=room_attendee.get("responseStatus") == "declined",
    )
