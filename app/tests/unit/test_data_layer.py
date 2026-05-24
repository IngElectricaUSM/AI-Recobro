import pytest
from datetime import datetime, timezone

from app.data.database import build_session_factory, create_database_engine, init_database, session_scope
from app.data.daos.automation_job_dao import AutomationJobDao
from app.data.daos.evidence_dao import EvidenceDao
from app.data.daos.job_attachment_dao import JobAttachmentDao
from app.data.daos.job_workspace_dao import JobWorkspaceDao
from app.data.dtos.persistence import (
    AutomationJobCreateDTO,
    AutomationJobUpdateDTO,
    EvidenceCreateDTO,
    JobAttachmentCreateDTO,
    JobAttachmentUpdateDTO,
    JobWorkspaceCreateDTO,
)
from app.domain.enums import DownloadStatus, EvidenceType, JobStatus, JobType


@pytest.fixture
def session_factory(tmp_path):
    sqlite_path = tmp_path / "test.db"
    engine = create_database_engine(str(sqlite_path))
    init_database(engine)
    return build_session_factory(engine)


def test_automation_job_dao_create_and_duplicate_check(session_factory):
    accepted_at = datetime(2026, 5, 23, 10, 15, tzinfo=timezone.utc)
    create_payload = AutomationJobCreateDTO(
        uuid="job-123",
        incapacidad_uuid="inc-456",
        job_type=JobType.OCR_ADRES_RETHUS,
        callback_url="https://laravel-app.com/api/internal/automation/jobs/job-123/result",
        accepted_at=accepted_at,
    )

    with session_scope(session_factory) as session:
        dao = AutomationJobDao(session)
        assert dao.exists_by_uuid("job-123") is False
        created = dao.create(create_payload)
        assert dao.exists_by_uuid("job-123") is True

    assert created.uuid == "job-123"
    assert created.incapacidad_uuid == "inc-456"
    assert created.job_type == JobType.OCR_ADRES_RETHUS
    assert created.status == JobStatus.ACCEPTED
    assert created.progress == 0


def test_automation_job_dao_update_status(session_factory):
    accepted_at = datetime(2026, 5, 23, 10, 15, tzinfo=timezone.utc)
    finished_at = datetime(2026, 5, 23, 10, 20, tzinfo=timezone.utc)

    with session_scope(session_factory) as session:
        dao = AutomationJobDao(session)
        dao.create(
            AutomationJobCreateDTO(
                uuid="job-456",
                incapacidad_uuid="inc-456",
                job_type=JobType.EPS_RADICACION,
                callback_url="https://laravel-app.com/callback",
                accepted_at=accepted_at,
            )
        )

    with session_scope(session_factory) as session:
        dao = AutomationJobDao(session)
        updated = dao.update_by_uuid(
            "job-456",
            AutomationJobUpdateDTO(
                status=JobStatus.SUCCESS,
                progress=100,
                finished_at=finished_at,
            ),
        )

    assert updated is not None
    assert updated.status == JobStatus.SUCCESS
    assert updated.progress == 100
    assert updated.finished_at.replace(tzinfo=timezone.utc) == finished_at


def test_workspace_evidence_and_attachments(session_factory):
    accepted_at = datetime(2026, 5, 23, 10, 15, tzinfo=timezone.utc)
    captured_at = datetime(2026, 5, 23, 10, 39, 55, tzinfo=timezone.utc)

    with session_scope(session_factory) as session:
        AutomationJobDao(session).create(
            AutomationJobCreateDTO(
                uuid="job-789",
                incapacidad_uuid="inc-789",
                job_type=JobType.OCR_ADRES_RETHUS,
                callback_url="https://laravel-app.com/callback",
                accepted_at=accepted_at,
            )
        )

    with session_scope(session_factory) as session:
        workspace = JobWorkspaceDao(session).create(
            JobWorkspaceCreateDTO(job_uuid="job-789", root_path="/tmp/airecobro/jobs/job-789")
        )
        attachment = JobAttachmentDao(session).create(
            JobAttachmentCreateDTO(
                job_uuid="job-789",
                archivo_id=1001,
                attachment_type="CERTIFICADO_INCAPACIDAD",
                nombre_original="incapacidad.pdf",
                mime_type="application/pdf",
                size_kb=850,
            )
        )
        evidence = EvidenceDao(session).create(
            EvidenceCreateDTO(
                job_uuid="job-789",
                incapacidad_uuid="inc-789",
                evidence_type=EvidenceType.SCREENSHOT_FINAL,
                storage_key="evidences/inc-789/job-789/final.png",
                mime_type="image/png",
                checksum="sha256:example",
                captured_at=captured_at,
            )
        )

    assert workspace.job_uuid == "job-789"
    assert attachment.download_status == DownloadStatus.PENDING

    with session_scope(session_factory) as session:
        updated_attachment = JobAttachmentDao(session).update_by_id(
            attachment.id,
            JobAttachmentUpdateDTO(
                local_path="/tmp/airecobro/jobs/job-789/incapacidad.pdf",
                download_status=DownloadStatus.DOWNLOADED,
            ),
        )
        evidences = EvidenceDao(session).list_by_job_uuid("job-789")
        attachments = JobAttachmentDao(session).list_by_job_uuid("job-789")

    assert updated_attachment is not None
    assert updated_attachment.download_status == DownloadStatus.DOWNLOADED
    assert len(evidences) == 1
    assert evidences[0].storage_key == evidence.storage_key
    assert len(attachments) == 1


def test_schemas_accept_spec_payload():
    from app.schemas.requests import AutomationJobRequest

    payload = {
        "job": {
            "uuid": "job-123",
            "type": "ocr_adres_rethus",
            "callback_url": "https://laravel-app.com/api/internal/automation/jobs/job-123/result",
        },
        "empresa": {
            "id": 33,
            "tipo_identificacion": "NIT",
            "numero_identificacion": "900123456",
            "razon_social": "EMPRESA SAS",
        },
        "trabajador": {
            "id": 789,
            "tipo_documento": "CC",
            "numero_documento": "123456789",
            "nombres": "JUAN CARLOS",
            "apellidos": "PEREZ LOPEZ",
        },
        "caso_preliminar": {
            "id": 456,
            "uuid": "inc-456",
            "estado_actual": "pendiente_extraccion",
        },
        "adjuntos": [
            {
                "tipo": "CERTIFICADO_INCAPACIDAD",
                "archivo_id": 1001,
                "nombre_original": "incapacidad.pdf",
                "mime_type": "application/pdf",
                "size_kb": 850,
                "url_temporal": "https://storage-temporal.example.com/signed-url",
            }
        ],
    }
    request = AutomationJobRequest.model_validate(payload)
    assert request.job.uuid == "job-123"
    assert request.caso_preliminar.uuid == "inc-456"
