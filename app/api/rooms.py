"""`GET /rooms`: every room with its live status, filtered and sorted.

Filters are case- and accent-insensitive (Q11); so are `status`, `sort` and `order` values.
Only the filters given are echoed back in `filters` (Q10).
"""

from collections.abc import Sequence
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BeforeValidator

from app.api.deps import Data, Rules
from app.api.views import room_view
from app.clock import now_utc
from app.domain.text import fold
from app.errors import GoogleUnavailable, InvalidParameter, error_responses
from app.schemas import Room, RoomFilters, RoomsResponse, RoomStatus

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
    responses=error_responses(InvalidParameter, GoogleUnavailable),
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
    status: Annotated[RoomStatus | None, Lowercased, Query()] = None,
    capacity_min: Annotated[int | None, Query(ge=0, description="Capacité minimale.")] = None,
    capacity_max: Annotated[int | None, Query(ge=0, description="Capacité maximale.")] = None,
    sort: Annotated[
        SortField | None,
        Lowercased,
        Query(description="Tri. `status` : de la plus disponible à la moins disponible."),
    ] = None,
    order: Annotated[Order, Lowercased, Query()] = "asc",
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
