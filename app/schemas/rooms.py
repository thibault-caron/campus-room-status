import datetime as dt

from pydantic import BaseModel, Field

from app.schemas.common import BuildingRef, Event, RoomStatus, UtcDatetime


class Room(BaseModel):
    code: str = Field(description="Identifiant de la salle (`resourceName` dans Google).")
    name: str
    building: BuildingRef | None = Field(description="`null` si la salle n'a pas de bâtiment.")
    floor: str | None
    capacity: int = Field(ge=0)
    type: str
    status: RoomStatus
    current_event: Event | None = Field(description="`null` si la salle est libre.")
    next_event: Event | None = Field(
        description="Prochain événement d'ici demain soir, sinon `null`."
    )


def _omitted_if_none(value: object) -> bool:
    return value is None


class RoomFilters(BaseModel):
    """Rappel des filtres reçus. Les filtres non fournis sont omis."""

    building: str | None = Field(default=None, exclude_if=_omitted_if_none)
    type: str | None = Field(default=None, exclude_if=_omitted_if_none)
    status: RoomStatus | None = Field(default=None, exclude_if=_omitted_if_none)
    capacity_min: int | None = Field(default=None, exclude_if=_omitted_if_none)
    capacity_max: int | None = Field(default=None, exclude_if=_omitted_if_none)


class RoomsResponse(BaseModel):
    timestamp: UtcDatetime
    filters: RoomFilters
    count: int
    rooms: list[Room]


class RoomDetail(Room):
    schedule_today: list[Event] = Field(description="Événements du jour, par ordre chronologique.")


class RoomDetailResponse(BaseModel):
    timestamp: UtcDatetime
    room: RoomDetail


class Period(BaseModel):
    start: dt.date
    end: dt.date = Field(description="Exclu.")


class ScheduleResponse(BaseModel):
    room_code: str
    period: Period
    events: list[Event]
