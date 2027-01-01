from fastapi import APIRouter

from app.api.deps import Data
from app.api.views import building_view
from app.clock import now_utc
from app.errors import GoogleUnavailable, RateLimitExceeded, error_responses
from app.openapi import BUILDINGS_EXAMPLE, json_example
from app.schemas import BuildingsResponse

router = APIRouter(tags=["Bâtiments"])


@router.get(
    "/buildings",
    summary="Liste des bâtiments",
    response_model=BuildingsResponse,
    description="Tous les bâtiments, triés par identifiant.",
    responses={
        200: json_example(BUILDINGS_EXAMPLE, "Liste des bâtiments"),
        **error_responses(RateLimitExceeded, GoogleUnavailable),
    },
)
async def list_buildings(data: Data) -> BuildingsResponse:
    directory = await data.directory()
    return BuildingsResponse(
        timestamp=now_utc(), buildings=[building_view(b) for b in directory.buildings]
    )
