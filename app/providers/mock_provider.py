"""Mock provider: Google-format fixtures, no Google account needed (decision Q17).

Buildings and rooms come from `fixtures/*.json`. Events are generated:

- On the **anchor day** (the day the provider was created), a scripted scenario relative to the
  anchor time, so a fresh demo always shows every status and the screens evolve like a real day:

  | Room       | At startup                                                       |
  |------------|------------------------------------------------------------------|
  | AMPHI-A    | occupied, next course later                                      |
  | LAB-INFO-1 | upcoming (TP starts in 20 min)                                   |
  | LAB-INFO-2 | occupied by back-to-back TPs (group 1, then group 2)             |
  | SALLE-A101 | maintenance                                                      |
  | AMPHI-B    | available, conference in 3 h                                     |
  | SALLE-B101 | occupied by a private event ("Réservé")                          |
  | SALLE-B102 | available: its events are cancelled / declined                   |
  | BOX-01     | available, no building, never booked                             |

- On other **weekdays**, a regular timetable (4 slots per day) in every room but BOX-01.

`fail_admin` / `fail_calendar` simulate a Google outage (degraded-mode demo). They are
initialised from MOCK_FAIL_* and can be flipped at runtime.
"""

import json
from collections.abc import Callable, Sequence
from datetime import date, datetime, time, timedelta
from importlib.resources import files
from typing import Any

from app.clock import now_utc
from app.config import Settings
from app.domain.calendar import CalendarEvent
from app.domain.models import Building, Room
from app.providers.base import ProviderError
from app.providers.google_format import (
    buildings_from_google,
    event_from_google,
    rooms_from_google,
)

GoogleEvent = dict[str, Any]

TEACHERS = ["M. Dupont", "Mme Martin", "M. Bernard", "Mme Leroy", "M. Moreau"]
TIMETABLE_SLOTS = [
    ((8, 0), (10, 0)),
    ((10, 15), (12, 15)),
    ((13, 30), (15, 30)),
    ((15, 45), (17, 45)),
]
TIMETABLE_TITLES = [
    "Cours Architecture Logicielle",
    "TP DevOps",
    "Cours Base de données",
    "TD Algorithmique",
    "TP Réseaux",
    "Projet tutoré",
]
NO_TIMETABLE = {"BOX-01"}


def _load_fixture(name: str) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(
        files("app.providers").joinpath("fixtures", name).read_text(encoding="utf-8")
    )
    return data


class MockProvider:
    def __init__(self, settings: Settings, anchor: datetime | None = None):
        self._tz = settings.tz
        self.fail_admin = settings.mock_fail_admin
        self.fail_calendar = settings.mock_fail_calendar
        anchor = (anchor or now_utc()).astimezone(self._tz)
        # floor to 5 minutes so event times look like real bookings
        self.anchor = anchor.replace(
            minute=anchor.minute - anchor.minute % 5, second=0, microsecond=0
        )
        self._raw_buildings = _load_fixture("buildings.json")
        self._raw_rooms = _load_fixture("rooms.json")
        self._code_by_calendar = {
            r["resourceEmail"].casefold(): r["resourceName"] for r in self._raw_rooms
        }

    # --- Provider interface -----------------------------------------------------------------

    async def list_buildings(self) -> list[Building]:
        self._check("admin")
        return buildings_from_google(self._raw_buildings)

    async def list_rooms(self) -> list[Room]:
        self._check("admin")
        return rooms_from_google(self._raw_rooms)

    async def list_events(
        self, calendar_ids: Sequence[str], start: datetime, end: datetime
    ) -> dict[str, list[CalendarEvent]]:
        self._check("calendar")
        days = self._days(start, end)
        result: dict[str, list[CalendarEvent]] = {}
        for calendar_id in calendar_ids:
            code = self._code_by_calendar.get(calendar_id.casefold())
            raw_events = [] if code is None else [e for d in days for e in self._events_on(code, d)]
            events = [event_from_google(raw, calendar_id, self._tz) for raw in raw_events]
            result[calendar_id] = sorted(
                (e for e in events if e.overlaps(start, end)), key=lambda e: (e.start, e.end)
            )
        return result

    # --- Internals ---------------------------------------------------------------------------

    def _check(self, source: str) -> None:
        if source == "admin" and self.fail_admin:
            raise ProviderError("admin", "simulated Admin SDK outage (mock)")
        if source == "calendar" and self.fail_calendar:
            raise ProviderError("calendar", "simulated Calendar API outage (mock)")

    def _days(self, start: datetime, end: datetime) -> list[date]:
        first = start.astimezone(self._tz).date()
        last = (end - timedelta(microseconds=1)).astimezone(self._tz).date()
        return [first + timedelta(days=i) for i in range((last - first).days + 1)]

    def _events_on(self, code: str, day: date) -> list[GoogleEvent]:
        if day == self.anchor.date():
            scenario = SCENARIO.get(code)
            if scenario is not None:
                return scenario(self, code)
        if day.weekday() < 5 and code not in NO_TIMETABLE:
            return self._timetable(code, day)
        return []

    def _timetable(self, code: str, day: date) -> list[GoogleEvent]:
        seed = sum(map(ord, code)) + day.toordinal()
        events = []
        for i, ((h1, m1), (h2, m2)) in enumerate(TIMETABLE_SLOTS):
            if (seed + i) % 3 == 0:  # leave about a third of the slots free
                continue
            events.append(
                self._event(
                    code,
                    TIMETABLE_TITLES[(seed + i) % len(TIMETABLE_TITLES)],
                    datetime.combine(day, time(h1, m1), tzinfo=self._tz),
                    datetime.combine(day, time(h2, m2), tzinfo=self._tz),
                    TEACHERS[(seed + i) % len(TEACHERS)],
                )
            )
        return events

    def _at(self, minutes: int) -> datetime:
        return self.anchor + timedelta(minutes=minutes)

    def _event(
        self,
        code: str,
        title: str | None,
        start: datetime,
        end: datetime,
        organizer: str,
        **extra: Any,
    ) -> GoogleEvent:
        """A Calendar v3 `Event` resource, as Google returns it for a room calendar."""
        calendar_id = next(k for k, v in self._code_by_calendar.items() if v == code)
        event: GoogleEvent = {
            "kind": "calendar#event",
            "id": f"mock-{code}-{start:%Y%m%d%H%M}".lower(),
            "status": "confirmed",
            "start": {"dateTime": start.isoformat(), "timeZone": str(self._tz)},
            "end": {"dateTime": end.isoformat(), "timeZone": str(self._tz)},
            "organizer": {
                "email": organizer.split()[-1].lower() + "@campus.example",
                "displayName": organizer,
            },
            "attendees": [{"email": calendar_id, "resource": True, "responseStatus": "accepted"}],
        }
        if title is not None:
            event["summary"] = title
        event.update(extra)
        return event


def _amphi_a(p: MockProvider, code: str) -> list[GoogleEvent]:
    return [
        p._event(code, "Cours Architecture Logicielle", p._at(-30), p._at(90), "M. Dupont"),
        p._event(code, "Cours Base de données", p._at(120), p._at(240), "Mme Martin"),
    ]


def _lab_info_1(p: MockProvider, code: str) -> list[GoogleEvent]:
    return [p._event(code, "TP DevOps", p._at(20), p._at(140), "M. Bernard")]


def _lab_info_2(p: MockProvider, code: str) -> list[GoogleEvent]:
    return [
        p._event(code, "TP Réseaux - groupe 1", p._at(-20), p._at(40), "Mme Leroy"),
        p._event(code, "TP Réseaux - groupe 2", p._at(40), p._at(100), "Mme Leroy"),
    ]


def _salle_a101(p: MockProvider, code: str) -> list[GoogleEvent]:
    return [
        p._event(code, "Maintenance vidéoprojecteur", p._at(-60), p._at(180), "Service technique")
    ]


def _amphi_b(p: MockProvider, code: str) -> list[GoogleEvent]:
    return [p._event(code, "Conférence Cybersécurité", p._at(180), p._at(300), "M. Moreau")]


def _salle_b101(p: MockProvider, code: str) -> list[GoogleEvent]:
    # Private event read with a delegated admin: Google omits the summary.
    return [p._event(code, None, p._at(-15), p._at(45), "Mme Martin", visibility="private")]


def _salle_b102(p: MockProvider, code: str) -> list[GoogleEvent]:
    declined = p._event(code, "Réunion pédagogique", p._at(-10), p._at(50), "M. Dupont")
    declined["attendees"][0]["responseStatus"] = "declined"
    return [
        p._event(code, "TD annulé", p._at(-10), p._at(50), "M. Bernard", status="cancelled"),
        declined,
    ]


SCENARIO: dict[str, Callable[[MockProvider, str], list[GoogleEvent]]] = {
    "AMPHI-A": _amphi_a,
    "LAB-INFO-1": _lab_info_1,
    "LAB-INFO-2": _lab_info_2,
    "SALLE-A101": _salle_a101,
    "AMPHI-B": _amphi_b,
    "SALLE-B101": _salle_b101,
    "SALLE-B102": _salle_b102,
    "BOX-01": lambda p, code: [],
}
