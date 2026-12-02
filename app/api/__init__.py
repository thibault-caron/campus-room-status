"""HTTP layer: routers of the `/api/v1` contract (`02-api-contract.md`)."""

from app.api.buildings import router as buildings_router
from app.api.health import router as health_router
from app.api.rooms import router as rooms_router

__all__ = ["buildings_router", "health_router", "rooms_router"]
