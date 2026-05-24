from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.dtos.persistence import (
    AutomationJobCreateDTO,
    AutomationJobDTO,
    AutomationJobUpdateDTO,
)
from app.data.entities.automation_job import AutomationJobEntity
from app.domain.enums import JobStatus


class AutomationJobDao:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, payload: AutomationJobCreateDTO) -> AutomationJobDTO:
        entity = AutomationJobEntity(
            uuid=payload.uuid,
            incapacidad_uuid=payload.incapacidad_uuid,
            job_type=payload.job_type.value,
            status=JobStatus.ACCEPTED.value,
            progress=0,
            callback_url=payload.callback_url,
            accepted_at=payload.accepted_at,
        )
        self._session.add(entity)
        self._session.flush()
        self._session.refresh(entity)
        return AutomationJobDTO.model_validate(entity)

    def get_by_uuid(self, job_uuid: str) -> AutomationJobDTO | None:
        entity = self._session.scalar(
            select(AutomationJobEntity).where(AutomationJobEntity.uuid == job_uuid)
        )
        if entity is None:
            return None
        return AutomationJobDTO.model_validate(entity)

    def exists_by_uuid(self, job_uuid: str) -> bool:
        entity = self._session.scalar(
            select(AutomationJobEntity.id).where(AutomationJobEntity.uuid == job_uuid)
        )
        return entity is not None

    def update_by_uuid(self, job_uuid: str, payload: AutomationJobUpdateDTO) -> AutomationJobDTO | None:
        entity = self._session.scalar(
            select(AutomationJobEntity).where(AutomationJobEntity.uuid == job_uuid)
        )
        if entity is None:
            return None

        if payload.status is not None:
            entity.status = payload.status.value
        if payload.progress is not None:
            entity.progress = payload.progress
        if payload.finished_at is not None:
            entity.finished_at = payload.finished_at

        self._session.flush()
        self._session.refresh(entity)
        return AutomationJobDTO.model_validate(entity)
