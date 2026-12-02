"""Types shared by every response of the contract (`_Docs/Subject synthesis/02-api-contract.md`)."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, PlainSerializer, WithJsonSchema


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


def _format_utc(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


UtcDatetime = Annotated[
    AwareDatetime,
    AfterValidator(_to_utc),
    PlainSerializer(_format_utc, return_type=str),
    WithJsonSchema({"type": "string", "format": "date-time", "examples": ["2025-01-23T14:30:00Z"]}),
]
"""Timezone-aware datetime, always serialized as ISO 8601 UTC with `Z`, second precision.

Naive datetimes are rejected: a time without an offset is a bug in this API.
"""


class RoomStatus(StrEnum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    UPCOMING = "upcoming"
    MAINTENANCE = "maintenance"


class Event(BaseModel):
    title: str
    start: UtcDatetime
    end: UtcDatetime
    organizer: str


class BuildingRef(BaseModel):
    id: str
    name: str
