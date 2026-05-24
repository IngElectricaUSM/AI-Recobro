from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.dtos.persistence import (
    JobAttachmentCreateDTO,
    JobAttachmentDTO,
    JobAttachmentUpdateDTO,
)
from app.data.entities.job_attachment import JobAttachmentEntity
from app.domain.enums import DownloadStatus


class JobAttachmentDao:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, payload: JobAttachmentCreateDTO) -> JobAttachmentDTO:
        entity = JobAttachmentEntity(
            job_uuid=payload.job_uuid,
            archivo_id=payload.archivo_id,
            attachment_type=payload.attachment_type,
            nombre_original=payload.nombre_original,
            mime_type=payload.mime_type,
            size_kb=payload.size_kb,
            download_status=DownloadStatus.PENDING.value,
        )
        self._session.add(entity)
        self._session.flush()
        self._session.refresh(entity)
        return JobAttachmentDTO.model_validate(entity)

    def create_many(self, payloads: list[JobAttachmentCreateDTO]) -> list[JobAttachmentDTO]:
        return [self.create(payload) for payload in payloads]

    def list_by_job_uuid(self, job_uuid: str) -> list[JobAttachmentDTO]:
        entities = self._session.scalars(
            select(JobAttachmentEntity)
            .where(JobAttachmentEntity.job_uuid == job_uuid)
            .order_by(JobAttachmentEntity.id.asc())
        ).all()
        return [JobAttachmentDTO.model_validate(entity) for entity in entities]

    def update_by_id(
        self, attachment_id: int, payload: JobAttachmentUpdateDTO
    ) -> JobAttachmentDTO | None:
        entity = self._session.get(JobAttachmentEntity, attachment_id)
        if entity is None:
            return None

        if payload.local_path is not None:
            entity.local_path = payload.local_path
        if payload.download_status is not None:
            entity.download_status = payload.download_status.value

        self._session.flush()
        self._session.refresh(entity)
        return JobAttachmentDTO.model_validate(entity)
