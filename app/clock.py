"""Single source of "now", so tests can freeze time by patching `app.clock.now_utc`."""

from datetime import UTC, datetime


def now_utc() -> datetime:
    return datetime.now(UTC)
