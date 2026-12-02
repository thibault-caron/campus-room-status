"""Contract tests: the examples of the brief must round-trip through our models unchanged."""

import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from app.schemas import (
    BuildingsResponse,
    ErrorResponse,
    Event,
    HealthResponse,
    RoomDetailResponse,
    RoomFilters,
    RoomsResponse,
    ScheduleResponse,
)

CONTRACT = Path(__file__).parent / "contract"


@pytest.mark.parametrize(
    ("example", "model"),
    [
        ("buildings.json", BuildingsResponse),
        ("rooms.json", RoomsResponse),
        ("room_detail.json", RoomDetailResponse),
        ("schedule.json", ScheduleResponse),
        ("health.json", HealthResponse),
        ("error.json", ErrorResponse),
    ],
)
def test_contract_example_round_trips(example: str, model: type[BaseModel]) -> None:
    expected: dict[str, Any] = json.loads((CONTRACT / example).read_text(encoding="utf-8"))
    assert model.model_validate(expected).model_dump(mode="json") == expected


def _event(start: datetime, end: datetime) -> Event:
    return Event(title="TP", start=start, end=end, organizer="M. Bernard")


def test_datetimes_are_serialized_in_utc_with_z() -> None:
    paris = timezone(timedelta(hours=1))
    event = _event(
        datetime(2025, 1, 23, 15, 0, 0, 123456, tzinfo=paris),
        datetime(2025, 1, 23, 17, 0, tzinfo=paris),
    )
    assert event.model_dump(mode="json")["start"] == "2025-01-23T14:00:00Z"
    assert event.model_dump(mode="json")["end"] == "2025-01-23T16:00:00Z"
    assert event.start.tzinfo == UTC


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(ValidationError):
        _event(datetime(2025, 1, 23, 14), datetime(2025, 1, 23, 16))  # noqa: DTZ001


def test_filters_echo_only_given_filters() -> None:
    assert RoomFilters().model_dump(mode="json") == {}
    assert RoomFilters(type="TP", capacity_min=20).model_dump(mode="json") == {
        "type": "TP",
        "capacity_min": 20,
    }


def test_room_without_building_serializes_null() -> None:
    example = json.loads((CONTRACT / "rooms.json").read_text(encoding="utf-8"))["rooms"][1]
    example["building"] = None
    room = RoomsResponse.model_validate(
        {"timestamp": "2025-01-23T14:30:00Z", "filters": {}, "count": 1, "rooms": [example]}
    )
    assert room.model_dump(mode="json")["rooms"][0]["building"] is None


def test_filters_schema_documents_each_filter() -> None:
    schema = RoomFilters.model_json_schema(mode="serialization")
    assert set(schema["properties"]) == {
        "building",
        "type",
        "status",
        "capacity_min",
        "capacity_max",
    }
