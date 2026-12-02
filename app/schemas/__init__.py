"""Pydantic models of the shared JSON contract. Field names and nesting must not change."""

from app.schemas.buildings import Building, BuildingsResponse
from app.schemas.common import BuildingRef, Event, RoomStatus, UtcDatetime
from app.schemas.errors import ErrorDetail, ErrorResponse
from app.schemas.health import HealthResponse, HealthStatus
from app.schemas.rooms import (
    Period,
    Room,
    RoomDetail,
    RoomDetailResponse,
    RoomFilters,
    RoomsResponse,
    ScheduleResponse,
)

__all__ = [
    "Building",
    "BuildingRef",
    "BuildingsResponse",
    "ErrorDetail",
    "ErrorResponse",
    "Event",
    "HealthResponse",
    "HealthStatus",
    "Period",
    "Room",
    "RoomDetail",
    "RoomDetailResponse",
    "RoomFilters",
    "RoomStatus",
    "RoomsResponse",
    "ScheduleResponse",
    "UtcDatetime",
]
