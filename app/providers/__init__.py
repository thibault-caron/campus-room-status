"""Data providers (Google Workspace or mock) behind the `Provider` interface."""

from app.config import Settings
from app.providers.base import Provider, ProviderError
from app.providers.mock_provider import MockProvider

__all__ = ["MockProvider", "Provider", "ProviderError", "create_provider"]


def create_provider(settings: Settings) -> Provider:
    if settings.google_provider == "mock":
        return MockProvider(settings)
    raise NotImplementedError("GOOGLE_PROVIDER=google is implemented in step 10")
