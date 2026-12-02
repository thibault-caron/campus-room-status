from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.config import Settings
from app.domain.calendar import CalendarEvent, local_day_bounds
from app.domain.models import Room
from app.domain.status import StatusRules
from app.providers import MockProvider, ProviderError, create_provider
from app.schemas.common import RoomStatus

pytestmark = pytest.mark.anyio

PARIS = ZoneInfo("Europe/Paris")
ANCHOR = datetime(2025, 1, 23, 14, 32, tzinfo=PARIS)  # a Thursday
SETTINGS = Settings(_env_file=None)
RULES = StatusRules.from_settings(SETTINGS)


@pytest.fixture
def provider() -> MockProvider:
    return MockProvider(SETTINGS, anchor=ANCHOR)


async def events_of_day(
    provider: MockProvider, day: datetime
) -> tuple[list[Room], dict[str, list[CalendarEvent]]]:
    rooms = await provider.list_rooms()
    start, end = local_day_bounds(day.date(), PARIS)
    return rooms, await provider.list_events([r.calendar_id for r in rooms], start, end)


def test_anchor_is_floored_to_five_minutes(provider: MockProvider) -> None:
    assert provider.anchor == datetime(2025, 1, 23, 14, 30, tzinfo=PARIS)


async def test_buildings_and_rooms(provider: MockProvider) -> None:
    buildings = await provider.list_buildings()
    rooms = await provider.list_rooms()
    assert [b.id for b in buildings] == ["BAT-A", "BAT-B"]
    assert buildings[0].address == "10 rue de l'Innovation, 69000 Lyon"
    assert len(rooms) == 8  # VIDEOPROJ-01 (category OTHER) is not a room
    box = next(r for r in rooms if r.code == "BOX-01")
    assert (box.building_id, box.floor, box.name) == (None, None, "BOX-01")


async def test_scenario_at_startup_covers_every_status(provider: MockProvider) -> None:
    rooms, events = await events_of_day(provider, ANCHOR)
    statuses = {r.code: RULES.evaluate(events[r.calendar_id], provider.anchor) for r in rooms}
    assert {code: s.status for code, s in statuses.items()} == {
        "AMPHI-A": RoomStatus.OCCUPIED,
        "LAB-INFO-1": RoomStatus.UPCOMING,
        "LAB-INFO-2": RoomStatus.OCCUPIED,
        "SALLE-A101": RoomStatus.MAINTENANCE,
        "AMPHI-B": RoomStatus.AVAILABLE,
        "SALLE-B101": RoomStatus.OCCUPIED,
        "SALLE-B102": RoomStatus.AVAILABLE,
        "BOX-01": RoomStatus.AVAILABLE,
    }
    private = statuses["SALLE-B101"].current_event
    assert private is not None and private.title == "Réservé"
    assert statuses["SALLE-B102"].next_event is None  # cancelled + declined only
    assert statuses["BOX-01"].next_event is None


async def test_back_to_back_switch(provider: MockProvider) -> None:
    rooms, events = await events_of_day(provider, ANCHOR)
    lab2 = next(r for r in rooms if r.code == "LAB-INFO-2")
    switch = provider.anchor + timedelta(minutes=40)
    state = RULES.evaluate(events[lab2.calendar_id], switch)
    assert state.current_event is not None
    assert state.current_event.title == "TP Réseaux - groupe 2"
    assert state.current_event.start == switch


async def test_timetable_on_other_weekdays(provider: MockProvider) -> None:
    friday, saturday = ANCHOR + timedelta(days=1), ANCHOR + timedelta(days=2)
    _, friday_events = await events_of_day(provider, friday)
    _, saturday_events = await events_of_day(provider, saturday)
    assert friday_events["c_amphi-a@resource.calendar.google.com"]
    assert friday_events["c_box-01@resource.calendar.google.com"] == []
    assert all(events == [] for events in saturday_events.values())


async def test_events_are_limited_to_the_window(provider: MockProvider) -> None:
    calendar = "c_amphi-a@resource.calendar.google.com"
    start = provider.anchor + timedelta(minutes=100)  # after the first course ends
    events = await provider.list_events([calendar], start, start + timedelta(hours=1))
    assert [e.title for e in events[calendar]] == ["Cours Base de données"]


async def test_unknown_calendar_has_no_events(provider: MockProvider) -> None:
    start, end = local_day_bounds(ANCHOR.date(), PARIS)
    assert await provider.list_events(["nope@x"], start, end) == {"nope@x": []}


async def test_simulated_outages(provider: MockProvider) -> None:
    provider.fail_admin = True
    with pytest.raises(ProviderError) as admin_error:
        await provider.list_rooms()
    assert admin_error.value.source == "admin"

    provider.fail_admin, provider.fail_calendar = False, True
    await provider.list_rooms()
    with pytest.raises(ProviderError) as calendar_error:
        await provider.list_events([], ANCHOR, ANCHOR + timedelta(hours=1))
    assert calendar_error.value.source == "calendar"


def test_outage_switches_from_settings() -> None:
    provider = MockProvider(Settings(_env_file=None, mock_fail_calendar=True))
    assert (provider.fail_admin, provider.fail_calendar) == (False, True)


def test_create_provider() -> None:
    assert isinstance(create_provider(SETTINGS), MockProvider)
    google = Settings(
        _env_file=None,
        google_provider="google",
        google_service_account_file="/sa.json",
        google_admin_email="admin@campus.example",
    )
    with pytest.raises(NotImplementedError):
        create_provider(google)
