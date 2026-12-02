import pytest


@pytest.fixture
def anyio_backend() -> str:
    """Run `@pytest.mark.anyio` tests on asyncio only (AnyIO's plugin ships with Starlette)."""
    return "asyncio"
