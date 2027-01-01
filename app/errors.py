"""Error catalogue and exception handlers.

Every error leaves the API in the contract format:

    {"error": {"code": "ROOM_NOT_FOUND", "message": "...", "timestamp": "...Z"}}

Raise an `ApiError` subclass from anywhere; the handlers registered by `register_error_handlers`
turn it (and framework errors: unknown route, bad query params, crashes) into that format.
"""

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.clock import now_utc
from app.schemas.errors import ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)


# --- Catalogue ----------------------------------------------------------------


class ApiError(Exception):
    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    message: str = "Erreur interne du serveur"

    def __init__(self, message: str | None = None, headers: Mapping[str, str] | None = None):
        self.message = message or self.message
        self.headers = dict(headers or {})
        super().__init__(self.message)


class InvalidParameter(ApiError):
    status_code = 400
    code = "INVALID_PARAMETER"

    def __init__(self, name: str, reason: str):
        super().__init__(f"Le paramètre '{name}' est invalide : {reason}")


class InvalidDateRange(ApiError):
    status_code = 400
    code = "INVALID_DATE_RANGE"
    message = "La date de fin doit être postérieure à la date de début"


class RoomNotFound(ApiError):
    status_code = 404
    code = "ROOM_NOT_FOUND"

    def __init__(self, room_code: str):
        super().__init__(f"La salle avec le code '{room_code}' n'existe pas")


class NotFound(ApiError):
    status_code = 404
    code = "NOT_FOUND"
    message = "Ressource introuvable"


class MethodNotAllowed(ApiError):
    status_code = 405
    code = "METHOD_NOT_ALLOWED"
    message = "Méthode HTTP non autorisée"


class RateLimitExceeded(ApiError):
    status_code = 429
    code = "RATE_LIMIT_EXCEEDED"

    def __init__(self, retry_after_seconds: int):
        super().__init__(
            f"Trop de requêtes, réessayez dans {retry_after_seconds} secondes",
            headers={"Retry-After": str(retry_after_seconds)},
        )


class InternalError(ApiError):
    pass


class GoogleUnavailable(ApiError):
    status_code = 503
    code = "GOOGLE_UNAVAILABLE"
    message = "Le service Google est indisponible et aucune donnée en cache n'est disponible"


# Errors a route can document, as shown in Swagger UI.
_SAMPLES: dict[type[ApiError], ApiError] = {
    InvalidParameter: InvalidParameter("capacity_min", "un nombre entier est attendu"),
    InvalidDateRange: InvalidDateRange(),
    RoomNotFound: RoomNotFound("XXX"),
    RateLimitExceeded: RateLimitExceeded(42),
    GoogleUnavailable: GoogleUnavailable(),
}


def error_responses(*errors: type[ApiError]) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses=` entries for a route, with one named example per error.

    Several errors may share a status: `error_responses(InvalidParameter, InvalidDateRange)`
    documents both under 400.
    """
    responses: dict[int | str, dict[str, Any]] = {}
    for error in errors:
        sample = _SAMPLES[error]
        entry = responses.setdefault(
            error.status_code,
            {
                "model": ErrorResponse,
                "description": "",
                "content": {"application/json": {"examples": {}}},
            },
        )
        entry["description"] = " ou ".join(filter(None, [entry["description"], f"`{error.code}`"]))
        entry["content"]["application/json"]["examples"][error.code] = {
            "value": {
                "error": {
                    "code": sample.code,
                    "message": sample.message,
                    "timestamp": "2025-01-23T14:30:00Z",
                }
            }
        }
    return responses


# --- Handlers -----------------------------------------------------------------


def error_response(error: ApiError) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(code=error.code, message=error.message, timestamp=now_utc())
    )
    return JSONResponse(
        status_code=error.status_code,
        content=body.model_dump(mode="json"),
        headers=error.headers,
    )


def _reason_fr(error: Mapping[str, Any]) -> str:
    """French reason for the most common Pydantic validation errors (fallback: Pydantic's)."""
    ctx = error.get("ctx") or {}
    match error.get("type"):
        case "missing":
            return "paramètre obligatoire"
        case "int_parsing" | "int_type":
            return "un nombre entier est attendu"
        case "date_parsing" | "date_from_datetime_parsing" | "date_type":
            return "une date au format AAAA-MM-JJ est attendue"
        case "literal_error" | "enum":
            expected = str(ctx.get("expected", "?")).replace(" or ", " ou ")
            return f"valeur attendue parmi {expected}"
        case "greater_than_equal":
            return f"doit être supérieur ou égal à {ctx.get('ge')}"
        case "less_than_equal":
            return f"doit être inférieur ou égal à {ctx.get('le')}"
        case "string_too_short":
            return "ne doit pas être vide"
        case _:
            return str(error.get("msg", "valeur invalide"))


def _param_name(loc: Sequence[Any]) -> str:
    # loc looks like ("query", "capacity_min"); keep the parameter part.
    parts = [str(p) for p in loc[1:]] or [str(p) for p in loc]
    return ".".join(parts)


async def _handle_api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return error_response(exc)


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    first = exc.errors()[0]
    return error_response(InvalidParameter(_param_name(first["loc"]), _reason_fr(first)))


async def _handle_http_exception(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    error: ApiError
    if exc.status_code == 404:
        error = NotFound()
    elif exc.status_code == 405:
        error = MethodNotAllowed()
    else:
        error = ApiError(str(exc.detail))
        error.status_code = exc.status_code
        error.code = "HTTP_ERROR"
    error.headers.update(exc.headers or {})
    return error_response(error)


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return error_response(InternalError())


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(Exception, _handle_unexpected)
