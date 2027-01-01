"""`PUT /mock/outage`: start or stop a simulated Google outage while the server runs.

Demo tool for the degraded mode. Not part of the class contract, hence outside the API prefix.
Only registered when `GOOGLE_PROVIDER=mock` and `MOCK_CONTROLS=true` (see `create_app`).
"""

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Data
from app.api.health import health_report
from app.providers import MockProvider
from app.schemas import HealthResponse

router = APIRouter(tags=["Démo"])


class Outage(BaseModel):
    """APIs en panne. Un champ absent vaut `false` : `{}` rétablit tout."""

    model_config = ConfigDict(extra="forbid")

    admin: bool = Field(default=False, description="Panne de l'Admin SDK (bâtiments, salles).")
    calendar: bool = Field(default=False, description="Panne de Calendar (événements).")


@router.put(
    "/mock/outage",
    summary="Simuler une panne de Google",
    description="Applique la panne, rafraîchit le cache sans attendre son expiration, puis "
    "renvoie l'état obtenu (même format que `/health`).",
    response_model=HealthResponse,
)
async def set_outage(request: Request, data: Data, outage: Outage) -> HealthResponse:
    provider: MockProvider = request.app.state.provider
    provider.fail_admin = outage.admin
    provider.fail_calendar = outage.calendar
    await data.refresh_now()
    return health_report(data)
