from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import UtcDatetime

HealthStatus = Literal["healthy", "degraded", "unhealthy"]


class HealthResponse(BaseModel):
    status: HealthStatus = Field(
        description="`degraded` : données en cache servies, dernier appel à Google en échec. "
        "`unhealthy` : aucune donnée disponible."
    )
    version: str
    google_admin_api_connected: bool
    google_calendar_api_connected: bool
    last_sync: UtcDatetime | None = Field(
        description="Dernier rafraîchissement réussi des événements."
    )
    response_time_ms: int = Field(ge=0, description="Durée du dernier appel réussi à Google.")
