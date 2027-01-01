"""The published OpenAPI document matches what the API really returns."""

from typing import Any

import pytest
from pydantic import BaseModel

from app import openapi
from app.config import Settings
from app.main import create_app
from app.schemas import (
    BuildingsResponse,
    ErrorResponse,
    HealthResponse,
    RoomDetailResponse,
    RoomsResponse,
    ScheduleResponse,
)

ROOMS = "/api/v1/rooms"


@pytest.fixture(scope="module")
def spec() -> dict[str, Any]:
    return create_app(Settings(_env_file=None)).openapi()


@pytest.mark.parametrize(
    ("example", "model"),
    [
        (openapi.BUILDINGS_EXAMPLE, BuildingsResponse),
        (openapi.ROOMS_EXAMPLE, RoomsResponse),
        (openapi.ROOM_EXAMPLE, RoomDetailResponse),
        (openapi.SCHEDULE_EXAMPLE, ScheduleResponse),
        (openapi.HEALTH_EXAMPLE, HealthResponse),
        (openapi.UNHEALTHY_EXAMPLE, HealthResponse),
    ],
)
def test_examples_match_the_models(example: dict[str, Any], model: type[BaseModel]) -> None:
    assert model.model_validate(example).model_dump(mode="json") == example


def test_422_is_not_advertised(spec: dict[str, Any]) -> None:
    for path in spec["paths"].values():
        assert "422" not in path["get"]["responses"]
    assert "HTTPValidationError" not in spec["components"]["schemas"]


def test_every_route_has_a_success_example_and_schema(spec: dict[str, Any]) -> None:
    for path in spec["paths"].values():
        content = path["get"]["responses"]["200"]["content"]["application/json"]
        assert content["example"]
        assert content["schema"]


def test_errors_sharing_a_status_are_all_documented(spec: dict[str, Any]) -> None:
    response = spec["paths"][ROOMS + "/{code}/schedule"]["get"]["responses"]["400"]
    content = response["content"]["application/json"]
    assert content["schema"] == {"$ref": "#/components/schemas/ErrorResponse"}
    assert set(content["examples"]) == {"INVALID_PARAMETER", "INVALID_DATE_RANGE"}
    for code, example in content["examples"].items():
        assert ErrorResponse.model_validate(example["value"]).error.code == code
