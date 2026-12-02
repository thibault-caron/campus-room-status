import datetime as dt

from pydantic import BaseModel, Field

from app.schemas.common import BuildingRef, Event, RoomStatus, UtcDatetime


class Room(BaseModel):
    code: str = Field(description="Room identifier = Google `resourceName`.")
    name: str
    building: BuildingRef | None = Field(description="`null` when the resource has no building.")
    floor: str | None
    capacity: int = Field(ge=0)
    type: str
    status: RoomStatus
    current_event: Event | None
    next_event: Event | None


def _omitted_if_none(value: object) -> bool:
    return value is None


class RoomFilters(BaseModel):
    """Echo of the filters given in the query string. Filters not given are omitted."""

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
    schedule_today: list[Event] = Field(
        description="Events of the current campus day, chronological."
    )


class RoomDetailResponse(BaseModel):
    timestamp: UtcDatetime
    room: RoomDetail


class Period(BaseModel):
    start: dt.date
    end: dt.date = Field(description="Exclusive: `start=2025-01-23&end=2025-01-24` is one day.")


class ScheduleResponse(BaseModel):
    room_code: str
    period: Period
    events: list[Event]
