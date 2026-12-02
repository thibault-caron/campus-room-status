"""Rate limiting (decision Q12): `RATE_LIMIT` requests per client IP, one budget shared by every
route under the API prefix, counted in memory (fixed window, one process).

Exceeding it answers 429 in the standard error format with a `Retry-After` header (seconds).
Not counted: `/health` (polled by monitoring) and everything outside the API prefix (`/docs`,
`/openapi.json`).

Built directly on `limits` (the library behind slowapi): slowapi's middleware looks routes up in
`app.routes`, which recent FastAPI (seen on 0.165) no longer flattens for included routers, so it
exempted every request.

Behind a reverse proxy, the client IP is the proxy's unless uvicorn runs with
`--proxy-headers --forwarded-allow-ips=<proxy ip>`.
"""

import math
import time
from collections.abc import Collection

from limits import parse_many
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter
from starlette.types import ASGIApp, Receive, Scope, Send

from app.errors import RateLimitExceeded, error_response


class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        rate_limit: str,
        prefix: str,
        exempt_paths: Collection[str] = (),
    ):
        self.app = app
        self._items = parse_many(rate_limit)
        self._limiter = FixedWindowRateLimiter(MemoryStorage())
        self._prefix = prefix.rstrip("/")
        self._exempt = {p.rstrip("/") for p in exempt_paths}

    def _counted(self, path: str) -> bool:
        path = path.rstrip("/")
        in_api = path == self._prefix or path.startswith(self._prefix + "/")
        return in_api and path not in self._exempt

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and self._counted(scope["path"]):
            client = scope.get("client")
            key = client[0] if client else "unknown"
            for item in self._items:
                if not self._limiter.hit(item, key):
                    reset_at = self._limiter.get_window_stats(item, key).reset_time
                    retry_after = max(1, math.ceil(reset_at - time.time()))
                    await error_response(RateLimitExceeded(retry_after))(scope, receive, send)
                    return
        await self.app(scope, receive, send)
