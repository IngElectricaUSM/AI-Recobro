from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AcceptedJobResponse(BaseModel):
    job_uuid: str
    incapacidad_uuid: str
    status: Literal["accepted"]
    message: str
    accepted_at: datetime


class ErrorResponse(BaseModel):
    code: str
    message: str
    safe_detail: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    timestamp: datetime = Field(default_factory=datetime.now)
