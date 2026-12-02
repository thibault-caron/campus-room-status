from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import UtcDatetime

HealthStatus = Literal["healthy", "degraded", "unhealthy"]


class HealthResponse(BaseModel):
    status: HealthStatus = Field(
        description="`degraded`: serving cached data while Google is unreachable. "
        "`unhealthy`: no data available."
    )
    version: str
    google_admin_api_connected: bool
    google_calendar_api_connected: bool
    last_sync: UtcDatetime | None = Field(description="Last successful refresh from Google.")
    response_time_ms: int = Field(ge=0, description="Latency of the last Google call.")
