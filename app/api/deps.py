"""FastAPI dependencies: objects created once per app and shared by the routes."""

from typing import Annotated

from fastapi import Depends, Request

from app.cache import CampusData
from app.domain.status import StatusRules


def get_data(request: Request) -> CampusData:
    data: CampusData = request.app.state.data
    return data


def get_rules(request: Request) -> StatusRules:
    rules: StatusRules = request.app.state.rules
    return rules


Data = Annotated[CampusData, Depends(get_data)]
Rules = Annotated[StatusRules, Depends(get_rules)]
