"""Internal building and room model (provider-independent)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Building:
    id: str
    name: str
    address: str
    floors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Room:
    code: str  # = Google resourceName (decision Q1)
    name: str
    building_id: str | None
    floor: str | None
    capacity: int
    type: str
    calendar_id: str  # = Google resourceEmail, used to read the room's events
    resource_id: str  # Google's generated id, only used to break ties between duplicate codes
