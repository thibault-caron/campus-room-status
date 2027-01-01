"""FastAPI application factory and ASGI entry point (`uvicorn app.main:app`)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from app import __version__
from app.api import buildings_router, health_router, rooms_router
from app.cache import CampusData
from app.config import Settings, get_settings
from app.domain.status import StatusRules
from app.errors import register_error_handlers
from app.openapi import DESCRIPTION, TAGS, install_openapi
from app.providers import create_provider
from app.rate_limit import RateLimitMiddleware

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting campus-room-status %s (provider=%s)", __version__, settings.google_provider
        )
        data = CampusData(create_provider(settings), settings)
        app.state.data = data
        await data.start()  # cache warm-up: failures are logged, the API still starts
        try:
            yield
        finally:
            await data.stop()

    app = FastAPI(
        title="Campus Room Status",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        license_info={"name": "GPL-3.0", "identifier": "GPL-3.0-only"},
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.rules = StatusRules.from_settings(settings)
    register_error_handlers(app)

    api = APIRouter(prefix=settings.api_prefix)
    api.include_router(buildings_router)
    api.include_router(rooms_router)
    api.include_router(health_router)
    app.include_router(api)
    app.add_middleware(
        RateLimitMiddleware,
        rate_limit=settings.rate_limit,
        prefix=settings.api_prefix,
        exempt_paths=[f"{settings.api_prefix}/health"],
    )

    install_openapi(app)
    return app


app = create_app()
