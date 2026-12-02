from pydantic import BaseModel

from app.schemas.common import UtcDatetime


class Building(BaseModel):
    id: str
    name: str
    address: str
    floors: list[str]


class BuildingsResponse(BaseModel):
    timestamp: UtcDatetime
    buildings: list[Building]
