from fastapi import APIRouter

from app.api.deps import Data
from app.api.views import building_view
from app.clock import now_utc
from app.errors import GoogleUnavailable, RateLimitExceeded, error_responses
from app.schemas import BuildingsResponse

router = APIRouter(tags=["Bâtiments"])


@router.get(
    "/buildings",
    summary="Liste des bâtiments",
    response_model=BuildingsResponse,
    responses=error_responses(GoogleUnavailable, RateLimitExceeded),
)
async def list_buildings(data: Data) -> BuildingsResponse:
    directory = await data.directory()
    return BuildingsResponse(
        timestamp=now_utc(), buildings=[building_view(b) for b in directory.buildings]
    )
