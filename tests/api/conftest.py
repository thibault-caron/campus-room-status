from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_app(**settings: object) -> FastAPI:
    return create_app(Settings(_env_file=None, **settings))  # type: ignore[arg-type]


@pytest.fixture
def client() -> Iterator[TestClient]:
    """App on the mock provider. Its scenario is anchored at startup (see mock_provider.py),
    so the statuses below hold for the duration of a test."""
    with TestClient(make_app()) as test_client:
        yield test_client
