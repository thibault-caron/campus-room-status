"""`GET /health`: monitoring, computed from the cache only (never calls Google itself).

- `status` (Q8): `healthy`; `degraded` when data is cached but the last call to one of the
  Google APIs failed (stale data is being served); `unhealthy` when there is no data to serve
  (the live endpoints answer 503). `unhealthy` is also returned with HTTP **503**, so load
  balancers and the Docker healthcheck see it without parsing the body.
- `*_connected`: outcome of the last call to that API; `false` when it failed or was never made.
- `last_sync`: last successful refresh of the events (the live data).
- `response_time_ms` (Q9): latency of the last successful Google call, `0` before any.
"""

from fastapi import APIRouter, Response, status

from app import __version__
from app.api.deps import Data
from app.cache import CampusData
from app.openapi import HEALTH_EXAMPLE, UNHEALTHY_EXAMPLE, json_example
from app.schemas import HealthResponse, HealthStatus

router = APIRouter(tags=["Supervision"])


def health_report(data: CampusData) -> HealthResponse:
    admin, calendar = data.health["admin"], data.health["calendar"]
    overall: HealthStatus
    if not data.has_data:
        overall = "unhealthy"
    elif admin.connected is False or calendar.connected is False:
        overall = "degraded"
    else:
        overall = "healthy"

    successes = sorted(
        (h.last_success, h.last_latency_ms)
        for h in (admin, calendar)
        if h.last_success is not None and h.last_latency_ms is not None
    )
    return HealthResponse(
        status=overall,
        version=__version__,
        google_admin_api_connected=admin.connected is True,
        google_calendar_api_connected=calendar.connected is True,
        last_sync=data.last_sync,
        response_time_ms=successes[-1][1] if successes else 0,
    )


@router.get(
    "/health",
    summary="État de l'API et de la connexion à Google",
    response_model=HealthResponse,
    description="Calculé à partir du cache, sans appeler Google. "
    "Non soumis à la limite de requêtes.",
    responses={
        200: json_example(HEALTH_EXAMPLE, "`healthy` ou `degraded`"),
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthResponse,
            **json_example(UNHEALTHY_EXAMPLE, "`unhealthy` : aucune donnée disponible"),
        },
    },
)
async def get_health(data: Data, response: Response) -> HealthResponse:
    report = health_report(data)
    if report.status == "unhealthy":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return report
