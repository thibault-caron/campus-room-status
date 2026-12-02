"""FastAPI dependencies: objects created once per app and shared by the routes."""

from typing import Annotated

from fastapi import Depends, Request

from app.cache import CampusData
from app.config import Settings
from app.domain.status import StatusRules


def get_data(request: Request) -> CampusData:
    data: CampusData = request.app.state.data
    return data


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_rules(request: Request) -> StatusRules:
    rules: StatusRules = request.app.state.rules
    return rules


Data = Annotated[CampusData, Depends(get_data)]
Config = Annotated[Settings, Depends(get_app_settings)]
Rules = Annotated[StatusRules, Depends(get_rules)]
