from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import DownloadStatus, EvidenceType, JobStatus, JobType


class AutomationJobCreateDTO(BaseModel):
    uuid: str = Field(min_length=1)
    incapacidad_uuid: str = Field(min_length=1)
    job_type: JobType
    callback_url: str = Field(min_length=1)
    accepted_at: datetime


class AutomationJobUpdateDTO(BaseModel):
    status: JobStatus | None = None
    progress: int | None = None
    finished_at: datetime | None = None


class AutomationJobDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    uuid: str
    incapacidad_uuid: str
    job_type: JobType
    status: JobStatus
    progress: int
    callback_url: str
    accepted_at: datetime
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JobWorkspaceCreateDTO(BaseModel):
    job_uuid: str = Field(min_length=1)
    root_path: str = Field(min_length=1)


class JobWorkspaceDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_uuid: str
    root_path: str
    created_at: datetime


class EvidenceCreateDTO(BaseModel):
    job_uuid: str = Field(min_length=1)
    incapacidad_uuid: str = Field(min_length=1)
    evidence_type: EvidenceType
    storage_key: str = Field(min_length=1)
    mime_type: str = Field(min_length=1)
    checksum: str | None = None
    captured_at: datetime


class EvidenceDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_uuid: str
    incapacidad_uuid: str
    evidence_type: EvidenceType
    storage_key: str
    mime_type: str
    checksum: str | None
    captured_at: datetime
    created_at: datetime


class JobAttachmentCreateDTO(BaseModel):
    job_uuid: str = Field(min_length=1)
    archivo_id: int
    attachment_type: str = Field(min_length=1)
    nombre_original: str = Field(min_length=1)
    mime_type: str = Field(min_length=1)
    size_kb: int = Field(ge=0)


class JobAttachmentUpdateDTO(BaseModel):
    local_path: str | None = None
    download_status: DownloadStatus | None = None


class JobAttachmentDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_uuid: str
    archivo_id: int
    attachment_type: str
    nombre_original: str
    mime_type: str
    size_kb: int
    local_path: str | None
    download_status: DownloadStatus
    created_at: datetime
    updated_at: datetime
