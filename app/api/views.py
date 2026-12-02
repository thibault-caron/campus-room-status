"""Domain objects -> contract schemas. Shared by the routes so every response looks the same."""

from collections.abc import Iterable

from app import schemas
from app.cache import Directory
from app.domain.calendar import CalendarEvent
from app.domain.models import Building, Room
from app.domain.status import RoomState


def event_view(event: CalendarEvent) -> schemas.Event:
    return schemas.Event(
        title=event.title, start=event.start, end=event.end, organizer=event.organizer
    )


def optional_event_view(event: CalendarEvent | None) -> schemas.Event | None:
    return None if event is None else event_view(event)


def events_view(events: Iterable[CalendarEvent]) -> list[schemas.Event]:
    return [event_view(e) for e in events]


def building_view(building: Building) -> schemas.Building:
    return schemas.Building(
        id=building.id, name=building.name, address=building.address, floors=list(building.floors)
    )


def building_ref(directory: Directory, building_id: str | None) -> schemas.BuildingRef | None:
    """`null` without a building (Q16). A building id unknown to the directory keeps its id."""
    if building_id is None:
        return None
    building = directory.building(building_id)
    return schemas.BuildingRef(id=building_id, name=building.name if building else building_id)


def room_view(room: Room, directory: Directory, state: RoomState) -> schemas.Room:
    return schemas.Room(
        code=room.code,
        name=room.name,
        building=building_ref(directory, room.building_id),
        floor=room.floor,
        capacity=room.capacity,
        type=room.type,
        status=state.status,
        current_event=optional_event_view(state.current_event),
        next_event=optional_event_view(state.next_event),
    )
