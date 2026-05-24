from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.dtos.persistence import JobWorkspaceCreateDTO, JobWorkspaceDTO
from app.data.entities.job_workspace import JobWorkspaceEntity


class JobWorkspaceDao:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, payload: JobWorkspaceCreateDTO) -> JobWorkspaceDTO:
        entity = JobWorkspaceEntity(
            job_uuid=payload.job_uuid,
            root_path=payload.root_path,
        )
        self._session.add(entity)
        self._session.flush()
        self._session.refresh(entity)
        return JobWorkspaceDTO.model_validate(entity)

    def get_by_job_uuid(self, job_uuid: str) -> JobWorkspaceDTO | None:
        entity = self._session.scalar(
            select(JobWorkspaceEntity).where(JobWorkspaceEntity.job_uuid == job_uuid)
        )
        if entity is None:
            return None
        return JobWorkspaceDTO.model_validate(entity)
