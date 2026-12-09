"""GoogleProvider against a fake Google: the real client builds the real URLs, a fake
`httplib2.Http` answers them with canned JSON (Admin SDK pages reuse the mock's fixtures, which
are in Google's format)."""

import json
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit
from zoneinfo import ZoneInfo

import httplib2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.config import Settings
from app.providers import create_provider
from app.providers.base import ProviderError
from app.providers.google_provider import SCOPES, GoogleProvider, load_credentials
from app.providers.mock_provider import _load_fixture

pytestmark = pytest.mark.anyio

PARIS = ZoneInfo("Europe/Paris")
START = datetime(2025, 1, 23, tzinfo=PARIS)
END = START + timedelta(days=1)
AMPHI_A = "c_amphi-a@resource.calendar.google.com"
LAB_1 = "c_lab-info-1@resource.calendar.google.com"
SETTINGS = Settings(_env_file=None)

ADMIN = "/admin/directory/v1/customer/my_customer/resources"
Query = dict[str, list[str]]
Handler = Callable[[str, Query], tuple[int, Any]]


class FakeGoogle:
    """Stand-in for `httplib2.Http`: routes each request to `handler(path, query)`."""

    def __init__(self, handler: Handler, delay: float = 0.0):
        self.handler = handler
        self.delay = delay
        self.requests: list[tuple[str, Query]] = []
        self.in_flight = 0
        self.max_in_flight = 0
        self._lock = threading.Lock()

    def request(self, uri: str, method: str = "GET", *args: Any, **kwargs: Any) -> Any:
        url = urlsplit(uri)
        path, query = unquote(url.path), parse_qs(url.query)
        with self._lock:
            self.requests.append((path, query))
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            time.sleep(self.delay)
            status, payload = self.handler(path, query)
        finally:
            with self._lock:
                self.in_flight -= 1
        if isinstance(payload, Exception):
            raise payload
        response = httplib2.Response({"status": status, "content-type": "application/json"})
        return response, json.dumps(payload).encode()


def google_error(status: int, reason: str = "backendError") -> dict[str, Any]:
    return {"error": {"code": status, "message": reason, "errors": [{"reason": reason}]}}


def event(summary: str, start: str, end: str, **extra: Any) -> dict[str, Any]:
    return {
        "summary": summary,
        "start": {"dateTime": start},
        "end": {"dateTime": end},
        "organizer": {"email": "prof@campus.example", "displayName": "M. Dupont"},
        **extra,
    }


def provider_for(handler: Handler, **kwargs: Any) -> tuple[GoogleProvider, FakeGoogle]:
    fake = FakeGoogle(handler, delay=kwargs.pop("delay", 0.0))
    return GoogleProvider(SETTINGS, http_factory=lambda: fake, num_retries=0, **kwargs), fake


def paged(items: list[Any], key: str, query: Query, page_size: int) -> dict[str, Any]:
    offset = int(query.get("pageToken", ["0"])[0])
    page: dict[str, Any] = {key: items[offset : offset + page_size]}
    if offset + page_size < len(items):
        page["nextPageToken"] = str(offset + page_size)
    return page


# --- Admin SDK ------------------------------------------------------------------------------


async def test_buildings_follow_pagination() -> None:
    raw = _load_fixture("buildings.json")
    provider, fake = provider_for(lambda p, q: (200, paged(raw, "buildings", q, 1)))

    buildings = await provider.list_buildings()

    assert [b.id for b in buildings] == sorted(b["buildingId"] for b in raw)
    assert len(fake.requests) == len(raw)
    path, query = fake.requests[0]
    assert path == f"{ADMIN}/buildings"
    assert query["maxResults"] == ["500"]


async def test_rooms_follow_pagination_and_reuse_the_mapping() -> None:
    raw = _load_fixture("rooms.json")
    provider, fake = provider_for(lambda p, q: (200, paged(raw, "items", q, 3)))

    rooms = await provider.list_rooms()

    mock_rooms = await create_provider(SETTINGS).list_rooms()  # same fixtures, same mapping
    assert rooms == mock_rooms
    assert all(path == f"{ADMIN}/calendars" for path, _ in fake.requests)
    assert len(fake.requests) == -(-len(raw) // 3)


async def test_customer_id_is_configurable() -> None:
    fake = FakeGoogle(lambda p, q: (200, {}))
    settings = Settings(_env_file=None, google_customer_id="C0abc123")
    provider = GoogleProvider(settings, http_factory=lambda: fake, num_retries=0)
    assert await provider.list_rooms() == []
    assert fake.requests[0][0] == "/admin/directory/v1/customer/C0abc123/resources/calendars"


@pytest.mark.parametrize(
    ("status", "reason"), [(403, "forbidden"), (401, "authError"), (500, "backendError")]
)
async def test_admin_errors_become_provider_errors(status: int, reason: str) -> None:
    provider, _ = provider_for(lambda p, q: (status, google_error(status, reason)))
    with pytest.raises(ProviderError) as info:
        await provider.list_rooms()
    assert info.value.source == "admin"
    assert f"HTTP {status}" in str(info.value)


# --- Calendar API ---------------------------------------------------------------------------


def calendar_handler(events: dict[str, list[Any]], page_size: int = 50) -> Handler:
    def handle(path: str, query: Query) -> tuple[int, Any]:
        calendar_id = path.removeprefix("/calendar/v3/calendars/").removesuffix("/events")
        if calendar_id not in events:
            return 404, google_error(404, "notFound")
        return 200, paged(events[calendar_id], "items", query, page_size)

    return handle


async def test_events_request_and_mapping() -> None:
    raw = {
        AMPHI_A: [
            event("Cours", "2025-01-23T10:00:00+01:00", "2025-01-23T12:00:00+01:00"),
            event(
                "Annulé",
                "2025-01-23T14:00:00+01:00",
                "2025-01-23T15:00:00+01:00",
                status="cancelled",
            ),
        ],
        LAB_1: [],
    }
    provider, fake = provider_for(calendar_handler(raw))

    events = await provider.list_events([AMPHI_A, LAB_1], START, END)

    assert set(events) == {AMPHI_A, LAB_1}
    assert events[LAB_1] == []
    course, cancelled = events[AMPHI_A]
    assert (course.title, course.organizer) == ("Cours", "M. Dupont")
    assert course.start == datetime(2025, 1, 23, 9, tzinfo=ZoneInfo("UTC"))
    assert cancelled.cancelled  # kept: the status rules ignore it

    path, query = next(r for r in fake.requests if AMPHI_A in r[0])
    assert path == f"/calendar/v3/calendars/{AMPHI_A}/events"
    assert query["timeMin"] == ["2025-01-23T00:00:00+01:00"]
    assert query["timeMax"] == ["2025-01-24T00:00:00+01:00"]
    assert query["singleEvents"] == ["true"]
    assert query["orderBy"] == ["startTime"]
    assert "nextPageToken" in query["fields"][0]


async def test_events_follow_pagination_and_are_sorted() -> None:
    raw = {
        AMPHI_A: [
            event(
                f"Cours {h}", f"2025-01-23T{h:02d}:00:00+01:00", f"2025-01-23T{h:02d}:30:00+01:00"
            )
            for h in (16, 8, 12, 10)
        ]
    }
    provider, fake = provider_for(calendar_handler(raw, page_size=3))

    events = (await provider.list_events([AMPHI_A], START, END))[AMPHI_A]

    assert [e.title for e in events] == ["Cours 8", "Cours 10", "Cours 12", "Cours 16"]
    assert len(fake.requests) == 2


async def test_all_day_event_is_clipped_to_the_campus_day() -> None:
    all_day = {
        "summary": "Maintenance",
        "start": {"date": "2025-01-22"},
        "end": {"date": "2025-01-23"},
    }
    provider, _ = provider_for(calendar_handler({AMPHI_A: [all_day]}))
    # Google's all-day boundaries follow the calendar's own timezone; ours follow the campus
    # one. An event ending at our period start is dropped like any other non-overlapping one.
    assert (await provider.list_events([AMPHI_A], START, END))[AMPHI_A] == []


async def test_missing_calendar_gives_no_events_not_an_outage(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gone = "c_deleted@resource.calendar.google.com"
    raw = {AMPHI_A: [event("Cours", "2025-01-23T10:00:00+01:00", "2025-01-23T11:00:00+01:00")]}
    provider, _ = provider_for(calendar_handler(raw))

    events = await provider.list_events([AMPHI_A, gone], START, END)

    assert events[gone] == []
    assert len(events[AMPHI_A]) == 1
    assert f"Calendar {gone} not found" in caplog.text


async def test_calendar_failure_fails_the_whole_call() -> None:
    def handle(path: str, query: Query) -> tuple[int, Any]:
        if LAB_1 in path:
            return 500, google_error(500)
        return 200, {"items": []}

    provider, _ = provider_for(handle)
    with pytest.raises(ProviderError) as info:
        await provider.list_events([AMPHI_A, LAB_1], START, END)
    assert info.value.source == "calendar"


async def test_network_error_becomes_provider_error() -> None:
    provider, _ = provider_for(lambda p, q: (0, TimeoutError("timed out")))
    with pytest.raises(ProviderError, match="network error"):
        await provider.list_events([AMPHI_A], START, END)


async def test_transient_errors_are_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("googleapiclient.http.time.sleep", lambda _: None)  # no backoff wait
    answers = iter([(503, google_error(503)), (429, google_error(429, "rateLimitExceeded"))])

    def handle(path: str, query: Query) -> tuple[int, Any]:
        return next(answers, (200, {"items": []}))

    fake = FakeGoogle(handle)
    provider = GoogleProvider(SETTINGS, http_factory=lambda: fake, num_retries=2)
    assert await provider.list_events([AMPHI_A], START, END) == {AMPHI_A: []}
    assert len(fake.requests) == 3


async def test_concurrent_calls_are_limited() -> None:
    calendars = [f"c_room-{i}@resource.calendar.google.com" for i in range(10)]
    provider, fake = provider_for(
        calendar_handler({c: [] for c in calendars}), delay=0.02, max_concurrent_calls=3
    )
    events = await provider.list_events(calendars, START, END)
    assert set(events) == set(calendars)
    assert 1 < fake.max_in_flight <= 3


# --- Credentials ----------------------------------------------------------------------------


def service_account_file(tmp_path: Path) -> Path:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    path = tmp_path / "service-account.json"
    path.write_text(
        json.dumps(
            {
                "type": "service_account",
                "project_id": "campus-room-status",
                "private_key_id": "test",
                "private_key": pem,
                "client_email": "rooms@campus-room-status.iam.gserviceaccount.com",
                "client_id": "1234567890",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        )
    )
    return path


def google_settings(key_file: Path) -> Settings:
    return Settings(
        _env_file=None,
        google_provider="google",
        google_service_account_file=key_file,
        google_admin_email="admin@campus.example",
    )


def test_credentials_impersonate_the_admin_with_read_only_scopes(tmp_path: Path) -> None:
    credentials = load_credentials(google_settings(service_account_file(tmp_path)))
    assert credentials.service_account_email.startswith("rooms@")
    assert credentials._subject == "admin@campus.example"
    assert tuple(credentials.scopes or ()) == SCOPES
    assert all(scope.endswith(".readonly") for scope in SCOPES)


def test_create_provider_builds_the_google_provider(tmp_path: Path) -> None:
    provider = create_provider(google_settings(service_account_file(tmp_path)))
    assert isinstance(provider, GoogleProvider)  # no network call at construction


def test_unreadable_key_file_fails_at_startup(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Cannot read GOOGLE_SERVICE_ACCOUNT_FILE"):
        create_provider(google_settings(tmp_path / "missing.json"))
