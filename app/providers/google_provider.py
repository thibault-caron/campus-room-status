"""Google Workspace provider: Admin SDK Directory (rooms, buildings) + Calendar API (events).

Authentication: a service account with domain-wide delegation impersonates a Workspace admin
(`GOOGLE_ADMIN_EMAIL`), with read-only scopes only. The Admin SDK requires an admin identity, and
an admin can read every resource calendar.

Calls:

| Data      | Endpoint                                   | Per refresh                      |
|-----------|--------------------------------------------|----------------------------------|
| buildings | `resources.buildings.list` (customer)      | 1 call per 500 buildings         |
| rooms     | `resources.calendars.list` (customer)      | 1 call per 500 resources         |
| events    | `events.list` on each room calendar        | 1 call per room (+ pages)        |

`events.list` is used rather than FreeBusy because the contract needs titles and organizers.
Recurring events are expanded (`singleEvents=true`) and only the fields the mapping reads are
requested. The JSON is converted by `google_format.py`, the same code the mock goes through.

The official client (`google-api-python-client`) is synchronous: each call runs in a worker
thread, with its own `httplib2.Http` (not thread-safe), and at most `MAX_CONCURRENT_CALLS` calls
in flight. Transient errors (5xx, 429, 403 rate limits) are retried by the client with
exponential backoff (`NUM_RETRIES`). Anything still failing becomes a `ProviderError`, which the
cache turns into "serve stale data" and `/health` into `*_connected=false`.
"""

import asyncio
import logging
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

import httplib2
from google.auth.exceptions import GoogleAuthError
from google.oauth2 import service_account
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.config import Settings
from app.domain.calendar import CalendarEvent
from app.domain.models import Building, Room
from app.providers.base import ProviderError, Source
from app.providers.google_format import (
    Json,
    buildings_from_google,
    event_from_google,
    rooms_from_google,
)

logger = logging.getLogger(__name__)

SCOPES = (
    "https://www.googleapis.com/auth/admin.directory.resource.calendar.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
)
NUM_RETRIES = 3
MAX_CONCURRENT_CALLS = 8
TIMEOUT_SECONDS = 15
ADMIN_PAGE_SIZE = 500  # Admin SDK maximum
EVENTS_PAGE_SIZE = 2500  # Calendar API maximum
EVENT_FIELDS = (
    "nextPageToken,"
    "items(status,summary,visibility,start,end,organizer(email,displayName),"
    "attendees(email,responseStatus))"
)
MISSING_CALENDAR_STATUSES = {404, 410}

HttpFactory = Callable[[], Any]
"""Returns a fresh `httplib2.Http`-like object (authorized in production, fake in tests)."""


class GoogleApiError(ProviderError):
    def __init__(self, source: Source, message: str, status: int | None = None):
        super().__init__(source, message)
        self.status = status


def load_credentials(settings: Settings) -> service_account.Credentials:
    """Service-account key + domain-wide delegation to `GOOGLE_ADMIN_EMAIL`, read-only scopes."""
    path = settings.google_service_account_file
    try:
        credentials: service_account.Credentials = (
            service_account.Credentials.from_service_account_file(  # type: ignore[no-untyped-call]
                str(path), scopes=SCOPES, subject=settings.google_admin_email
            )
        )
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Cannot read GOOGLE_SERVICE_ACCOUNT_FILE {path}: {exc}") from exc
    return credentials


def _rfc3339(value: datetime) -> str:
    return value.isoformat()


class GoogleProvider:
    def __init__(
        self,
        settings: Settings,
        *,
        http_factory: HttpFactory | None = None,
        num_retries: int = NUM_RETRIES,
        max_concurrent_calls: int = MAX_CONCURRENT_CALLS,
    ):
        self._tz = settings.tz
        self._customer = settings.google_customer_id
        self._num_retries = num_retries
        self._semaphore = asyncio.Semaphore(max_concurrent_calls)
        if http_factory is None:
            credentials = load_credentials(settings)

            def http_factory() -> Any:
                return AuthorizedHttp(credentials, http=httplib2.Http(timeout=TIMEOUT_SECONDS))

        self._http_factory = http_factory
        # Built from the discovery documents bundled with the client: no network call here.
        self._directory = build("admin", "directory_v1", http=http_factory(), static_discovery=True)
        self._calendar = build("calendar", "v3", http=http_factory(), static_discovery=True)

    # --- Provider interface -----------------------------------------------------------------

    async def list_buildings(self) -> list[Building]:
        buildings = self._directory.resources().buildings()
        request = buildings.list(customer=self._customer, maxResults=ADMIN_PAGE_SIZE)
        return buildings_from_google(await self._list_all("admin", buildings, request, "buildings"))

    async def list_rooms(self) -> list[Room]:
        calendars = self._directory.resources().calendars()
        request = calendars.list(customer=self._customer, maxResults=ADMIN_PAGE_SIZE)
        return rooms_from_google(await self._list_all("admin", calendars, request, "items"))

    async def list_events(
        self, calendar_ids: Sequence[str], start: datetime, end: datetime
    ) -> dict[str, list[CalendarEvent]]:
        results = await asyncio.gather(
            *(self._room_events(cid, start, end) for cid in calendar_ids),
            return_exceptions=True,
        )
        events: dict[str, list[CalendarEvent]] = {}
        for calendar_id, result in zip(calendar_ids, results, strict=True):
            if isinstance(result, BaseException):
                raise result
            events[calendar_id] = result
        return events

    # --- Internals ---------------------------------------------------------------------------

    async def _room_events(
        self, calendar_id: str, start: datetime, end: datetime
    ) -> list[CalendarEvent]:
        events = self._calendar.events()
        request = events.list(
            calendarId=calendar_id,
            timeMin=_rfc3339(start),
            timeMax=_rfc3339(end),
            singleEvents=True,
            orderBy="startTime",
            maxResults=EVENTS_PAGE_SIZE,
            fields=EVENT_FIELDS,
        )
        try:
            items = await self._list_all("calendar", events, request, "items")
        except GoogleApiError as exc:
            if exc.status not in MISSING_CALENDAR_STATUSES:
                raise
            # The room was deleted (or its calendar unshared) since the directory was loaded:
            # one room without events is better than the whole campus in degraded mode.
            logger.warning("Calendar %s not found, no events for this room: %s", calendar_id, exc)
            return []
        converted = (event_from_google(raw, calendar_id, self._tz) for raw in items)
        return sorted(
            (e for e in converted if e.overlaps(start, end)), key=lambda e: (e.start, e.end)
        )

    async def _list_all(
        self, source: Source, collection: Any, request: Any, field: str
    ) -> list[Json]:
        """Every item of a paginated `list` call."""
        items: list[Json] = []
        while request is not None:
            page = await self._execute(source, request)
            items.extend(page.get(field, []))
            request = collection.list_next(request, page)
        return items

    async def _execute(self, source: Source, request: Any) -> Json:
        async with self._semaphore:
            try:
                response: Json = await asyncio.to_thread(
                    request.execute, http=self._http_factory(), num_retries=self._num_retries
                )
            except HttpError as exc:
                raise GoogleApiError(
                    source, f"HTTP {exc.status_code} {exc.reason}", status=exc.status_code
                ) from exc
            except GoogleAuthError as exc:  # bad key, delegation not granted, token endpoint down
                raise GoogleApiError(source, f"authentication failed: {exc}") from exc
            except (httplib2.HttpLib2Error, OSError) as exc:  # network, DNS, timeout
                raise GoogleApiError(source, f"network error: {exc!r}") from exc
        return response
