from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.domain.enums import JobEvent, JobStatus


class JobEventMetadata(BaseModel):
    component: str
    attempt: int = 1
    safe_metadata: dict[str, Any] = Field(default_factory=dict)


class JobAuditEvent(BaseModel):
    job_uuid: str = Field(min_length=1)
    incapacidad_uuid: str = Field(min_length=1)
    event: JobEvent
    status: JobStatus
    progress: int = Field(ge=0, le=100)
    message: str
    timestamp: datetime
    metadata: JobEventMetadata
