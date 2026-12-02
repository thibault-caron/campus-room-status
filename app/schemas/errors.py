from pydantic import BaseModel

from app.schemas.common import UtcDatetime


class ErrorDetail(BaseModel):
    code: str
    message: str
    timestamp: UtcDatetime


class ErrorResponse(BaseModel):
    error: ErrorDetail
