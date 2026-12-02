"""FastAPI application factory and ASGI entry point (`uvicorn app.main:app`)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from app import __version__
from app.cache import CampusData
from app.config import Settings, get_settings
from app.errors import register_error_handlers
from app.providers import create_provider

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
        description="La dispo, en direct. Real-time availability of campus rooms.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    register_error_handlers(app)

    api = APIRouter(prefix=settings.api_prefix)
    # Routers (buildings, rooms, health) are included here in later steps.
    app.include_router(api)

    return app


app = create_app()
