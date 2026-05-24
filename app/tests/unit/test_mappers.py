from datetime import datetime, timezone

from app.data.mappers import evidence_dto_to_ref
from app.data.dtos.persistence import EvidenceDTO
from app.domain.enums import EvidenceType


def test_evidence_dto_to_ref_mapper():
    evidence_dto = EvidenceDTO(
        id=1,
        job_uuid="job-123",
        incapacidad_uuid="inc-456",
        evidence_type=EvidenceType.SCREENSHOT_FINAL,
        storage_key="evidences/inc-456/job-123/final.png",
        mime_type="image/png",
        checksum="sha256:example",
        captured_at=datetime(2026, 5, 23, 10, 39, 55, tzinfo=timezone.utc),
        created_at=datetime(2026, 5, 23, 10, 39, 56, tzinfo=timezone.utc),
    )

    evidence_ref = evidence_dto_to_ref(evidence_dto)

    assert evidence_ref.type == EvidenceType.SCREENSHOT_FINAL
    assert evidence_ref.storage_key == "evidences/inc-456/job-123/final.png"
