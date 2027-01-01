"""Room routes.

- `GET /rooms`: every room with its live status, filtered and sorted. Filters are case- and
  accent-insensitive (Q11); so are `status`, `sort` and `order` values. Only the filters given
  are echoed back in `filters` (Q10).
- `GET /rooms/{code}`: one room (code is case-insensitive, Q1) with its schedule of the current
  campus day (Q7).
- `GET /rooms/{code}/schedule`: events of a period `[start, end)`, `end` exclusive (Q5).
  Both dates are optional (Q6) and the period is capped at `SCHEDULE_MAX_DAYS`.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query
from pydantic import BeforeValidator

from app.api.deps import Config, Data, Rules
from app.api.views import events_view, room_view
from app.cache import Directory
from app.clock import now_utc
from app.domain.calendar import events_between, local_day_bounds, period_bounds, today
from app.domain.models import Room as DomainRoom
from app.domain.text import fold
from app.errors import (
    GoogleUnavailable,
    InvalidDateRange,
    InvalidParameter,
    RateLimitExceeded,
    RoomNotFound,
    error_responses,
)
from app.openapi import ROOM_EXAMPLE, ROOMS_EXAMPLE, SCHEDULE_EXAMPLE, json_example
from app.schemas import (
    Period,
    Room,
    RoomDetail,
    RoomDetailResponse,
    RoomFilters,
    RoomsResponse,
    RoomStatus,
    ScheduleResponse,
)

router = APIRouter(tags=["Salles"])

SortField = Literal["name", "capacity", "status"]
Order = Literal["asc", "desc"]

# `sort=status` goes from the most to the least available room.
STATUS_RANK = {
    RoomStatus.AVAILABLE: 0,
    RoomStatus.UPCOMING: 1,
    RoomStatus.OCCUPIED: 2,
    RoomStatus.MAINTENANCE: 3,
}


def _lower(value: object) -> object:
    return value.lower() if isinstance(value, str) else value


Lowercased = BeforeValidator(_lower)
RoomCode = Annotated[
    str, Path(description="Code de la salle, insensible à la casse.", examples=["AMPHI-A"])
]


def filter_rooms(rooms: Sequence[Room], filters: RoomFilters) -> list[Room]:
    def keep(room: Room) -> bool:
        if filters.building is not None and (
            room.building is None or fold(room.building.id) != fold(filters.building)
        ):
            return False
        if filters.type is not None and fold(room.type) != fold(filters.type):
            return False
        if filters.status is not None and room.status != filters.status:
            return False
        if filters.capacity_min is not None and room.capacity < filters.capacity_min:
            return False
        return filters.capacity_max is None or room.capacity <= filters.capacity_max

    return [room for room in rooms if keep(room)]


def sort_rooms(rooms: Sequence[Room], sort: SortField | None, order: Order) -> list[Room]:
    """Sort by `sort` (default: code). Ties are always by name then code, ascending."""
    result = sorted(rooms, key=lambda r: (fold(r.name), fold(r.code)))
    reverse = order == "desc"
    match sort:
        case None:
            result.sort(key=lambda r: fold(r.code), reverse=reverse)
        case "name":
            if reverse:
                result.reverse()
        case "capacity":
            result.sort(key=lambda r: r.capacity, reverse=reverse)  # stable: ties stay by name
        case "status":
            result.sort(key=lambda r: STATUS_RANK[r.status], reverse=reverse)
    return result


@router.get(
    "/rooms",
    summary="Liste des salles avec leur statut en temps réel",
    response_model=RoomsResponse,
    description="Les filtres se combinent (ET) et ignorent la casse et les accents. "
    "Sans `sort`, les salles sont triées par code.",
    responses={
        200: json_example(ROOMS_EXAMPLE, "Salles correspondant aux filtres"),
        **error_responses(InvalidParameter, RateLimitExceeded, GoogleUnavailable),
    },
)
async def list_rooms(
    data: Data,
    rules: Rules,
    building: Annotated[
        str | None, Query(min_length=1, description="Identifiant du bâtiment, ex. `BAT-A`.")
    ] = None,
    room_type: Annotated[
        str | None, Query(alias="type", min_length=1, description="Type de salle, ex. `TP`.")
    ] = None,
    status: Annotated[
        RoomStatus | None, Lowercased, Query(description="Statut en temps réel.")
    ] = None,
    capacity_min: Annotated[int | None, Query(ge=0, description="Capacité minimale.")] = None,
    capacity_max: Annotated[int | None, Query(ge=0, description="Capacité maximale.")] = None,
    sort: Annotated[
        SortField | None,
        Lowercased,
        Query(description="Tri. `status` : de la plus disponible à la moins disponible."),
    ] = None,
    order: Annotated[Order, Lowercased, Query(description="Sens du tri.")] = "asc",
) -> RoomsResponse:
    if capacity_min is not None and capacity_max is not None and capacity_min > capacity_max:
        raise InvalidParameter("capacity_min", "doit être inférieur ou égal à capacity_max")
    filters = RoomFilters(
        building=building,
        type=room_type,
        status=status,
        capacity_min=capacity_min,
        capacity_max=capacity_max,
    )

    directory = await data.directory()
    window = await data.events_window()
    now = now_utc()
    rooms = [
        room_view(room, directory, rules.evaluate(window.for_calendar(room.calendar_id), now))
        for room in directory.rooms
    ]
    rooms = sort_rooms(filter_rooms(rooms, filters), sort, order)
    return RoomsResponse(timestamp=now, filters=filters, count=len(rooms), rooms=rooms)


def find_room(directory: Directory, code: str) -> DomainRoom:
    room = directory.room(code)
    if room is None:
        raise RoomNotFound(code)
    return room


@router.get(
    "/rooms/{code}",
    summary="Détail d'une salle et son planning du jour",
    response_model=RoomDetailResponse,
    description="`schedule_today` couvre la journée en cours, à l'heure du campus.",
    responses={
        200: json_example(ROOM_EXAMPLE, "Détail de la salle"),
        **error_responses(RoomNotFound, RateLimitExceeded, GoogleUnavailable),
    },
)
async def get_room(
    data: Data, rules: Rules, settings: Config, code: RoomCode
) -> RoomDetailResponse:
    directory = await data.directory()
    room = find_room(directory, code)
    window = await data.events_window()
    now = now_utc()
    state = rules.evaluate(window.for_calendar(room.calendar_id), now)

    day_start, day_end = local_day_bounds(today(now, settings.tz), settings.tz)
    events = await data.room_events(room, day_start, day_end)
    detail = RoomDetail(
        **room_view(room, directory, state).model_dump(),
        schedule_today=events_view(events_between(events, day_start, day_end)),
    )
    return RoomDetailResponse(timestamp=now, room=detail)


@router.get(
    "/rooms/{code}/schedule",
    summary="Planning d'une salle sur une période",
    response_model=ScheduleResponse,
    description="Événements de la période `[start, end)`. Durée maximale : `SCHEDULE_MAX_DAYS` "
    "(31 jours par défaut).",
    responses={
        200: json_example(SCHEDULE_EXAMPLE, "Événements de la période"),
        **error_responses(
            InvalidParameter, InvalidDateRange, RoomNotFound, RateLimitExceeded, GoogleUnavailable
        ),
    },
)
async def get_room_schedule(
    data: Data,
    settings: Config,
    code: RoomCode,
    start: Annotated[
        date | None,
        Query(description="Premier jour (AAAA-MM-JJ, heure du campus). Défaut : aujourd'hui."),
    ] = None,
    end: Annotated[
        date | None,
        Query(
            description="Jour de fin **exclu** (AAAA-MM-JJ). Défaut : `start` + 1 jour. "
            "`start=2025-01-23&end=2025-01-24` renvoie la journée du 23."
        ),
    ] = None,
) -> ScheduleResponse:
    tz = settings.tz
    start = start or today(now_utc(), tz)
    end = end or start + timedelta(days=1)
    if end <= start:
        raise InvalidDateRange()
    if (end - start).days > settings.schedule_max_days:
        raise InvalidDateRange(
            f"La période demandée ne doit pas dépasser {settings.schedule_max_days} jours"
        )

    directory = await data.directory()
    room = find_room(directory, code)
    period_start, period_end = period_bounds(start, end, tz)
    events = await data.room_events(room, period_start, period_end)
    return ScheduleResponse(
        room_code=room.code,
        period=Period(start=start, end=end),
        events=events_view(events_between(events, period_start, period_end)),
    )
