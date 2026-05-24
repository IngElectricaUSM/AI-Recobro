from app.data.dtos.persistence import EvidenceDTO
from app.schemas.callbacks import EvidenceRef


def evidence_dto_to_ref(evidence_dto: EvidenceDTO) -> EvidenceRef:
    return EvidenceRef(
        type=evidence_dto.evidence_type,
        storage_key=evidence_dto.storage_key,
        mime_type=evidence_dto.mime_type,
        checksum=evidence_dto.checksum,
        captured_at=evidence_dto.captured_at,
    )
