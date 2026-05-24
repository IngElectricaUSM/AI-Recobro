from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.dtos.persistence import EvidenceCreateDTO, EvidenceDTO
from app.data.entities.evidence import EvidenceEntity


class EvidenceDao:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, payload: EvidenceCreateDTO) -> EvidenceDTO:
        entity = EvidenceEntity(
            job_uuid=payload.job_uuid,
            incapacidad_uuid=payload.incapacidad_uuid,
            evidence_type=payload.evidence_type.value,
            storage_key=payload.storage_key,
            mime_type=payload.mime_type,
            checksum=payload.checksum,
            captured_at=payload.captured_at,
        )
        self._session.add(entity)
        self._session.flush()
        self._session.refresh(entity)
        return EvidenceDTO.model_validate(entity)

    def list_by_job_uuid(self, job_uuid: str) -> list[EvidenceDTO]:
        entities = self._session.scalars(
            select(EvidenceEntity)
            .where(EvidenceEntity.job_uuid == job_uuid)
            .order_by(EvidenceEntity.captured_at.asc())
        ).all()
        return [EvidenceDTO.model_validate(entity) for entity in entities]
