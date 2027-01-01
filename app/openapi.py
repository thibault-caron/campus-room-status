"""OpenAPI polish: API description, response examples, and removal of what we never return.

The examples are the ones shown by Swagger UI. They follow the contract
(`_Docs/Subject synthesis/02-api-contract.md`) and are validated against the response models by
`tests/test_openapi.py`.
"""

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

DESCRIPTION = """\
**La dispo, en direct.** Disponibilité en temps réel des salles du campus, en lecture seule.

- Les dates-heures sont en **UTC** (ISO 8601, suffixe `Z`). Les jours (`start`, `end`) sont ceux du
  campus.
- Les intervalles sont semi-ouverts : un événement ou une période couvre `[start, end)`, `end` est
  **exclu**.
- Les données viennent d'un cache en mémoire, rafraîchi en arrière-plan. Si Google est
  indisponible, les dernières données connues restent servies : voir `GET /health`.
- Toutes les erreurs ont la même forme : `{"error": {"code", "message", "timestamp"}}`. Le champ
  `code` est stable, `message` est destiné à l'affichage.
"""

TAGS = [
    {"name": "Bâtiments", "description": "Bâtiments du campus et leurs étages."},
    {"name": "Salles", "description": "Salles, statut en temps réel et planning."},
    {"name": "Supervision", "description": "État du service, pour la surveillance."},
]

_NOW = "2025-01-23T14:30:00Z"
_COURSE = {
    "title": "Cours Architecture Logicielle",
    "start": "2025-01-23T14:00:00Z",
    "end": "2025-01-23T16:00:00Z",
    "organizer": "M. Dupont",
}
_NEXT_COURSE = {
    "title": "Cours Base de données",
    "start": "2025-01-23T16:30:00Z",
    "end": "2025-01-23T18:30:00Z",
    "organizer": "Mme Martin",
}
_ROOM = {
    "code": "AMPHI-A",
    "name": "Amphithéâtre A",
    "building": {"id": "BAT-A", "name": "Bâtiment A - Informatique"},
    "floor": "1",
    "capacity": 150,
    "type": "Cours magistral",
    "status": "occupied",
    "current_event": _COURSE,
    "next_event": _NEXT_COURSE,
}

BUILDINGS_EXAMPLE: dict[str, Any] = {
    "timestamp": _NOW,
    "buildings": [
        {
            "id": "BAT-A",
            "name": "Bâtiment A - Informatique",
            "address": "10 rue de l'Innovation, 69000 Lyon",
            "floors": ["RDC", "1", "2"],
        }
    ],
}
ROOMS_EXAMPLE: dict[str, Any] = {
    "timestamp": _NOW,
    "filters": {"building": "BAT-A", "status": "occupied"},
    "count": 1,
    "rooms": [_ROOM],
}
ROOM_EXAMPLE: dict[str, Any] = {
    "timestamp": _NOW,
    "room": {**_ROOM, "schedule_today": [_COURSE, _NEXT_COURSE]},
}
SCHEDULE_EXAMPLE: dict[str, Any] = {
    "room_code": "AMPHI-A",
    "period": {"start": "2025-01-23", "end": "2025-01-24"},
    "events": [_COURSE, _NEXT_COURSE],
}
HEALTH_EXAMPLE: dict[str, Any] = {
    "status": "healthy",
    "version": "1.0.0",
    "google_admin_api_connected": True,
    "google_calendar_api_connected": True,
    "last_sync": "2025-01-23T14:29:00Z",
    "response_time_ms": 45,
}
UNHEALTHY_EXAMPLE: dict[str, Any] = {
    **HEALTH_EXAMPLE,
    "status": "unhealthy",
    "google_admin_api_connected": False,
    "google_calendar_api_connected": False,
    "last_sync": None,
    "response_time_ms": 0,
}


def json_example(example: dict[str, Any], description: str) -> dict[str, Any]:
    """One entry of a route's `responses=`, e.g. `{200: json_example(ROOMS_EXAMPLE, "...")}`."""
    return {"description": description, "content": {"application/json": {"example": example}}}


def install_openapi(app: FastAPI) -> None:
    """Serve a schema without FastAPI's automatic 422: validation errors are 400 here."""

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            schema = get_openapi(
                title=app.title,
                version=app.version,
                description=app.description,
                license_info=app.license_info,
                tags=app.openapi_tags,
                routes=app.routes,
            )
            for path in schema["paths"].values():
                for operation in path.values():
                    operation["responses"].pop("422", None)
            for name in ("HTTPValidationError", "ValidationError"):
                schema["components"]["schemas"].pop(name, None)
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]
