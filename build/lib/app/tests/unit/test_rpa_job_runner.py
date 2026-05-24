import json
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import BusinessRuleError
from app.domain.enums import JobEvent, JobStatus, JobType
from app.schemas.requests import AutomationJobRequest
from app.workers.deps import JobRunnerDependencies, build_job_runner_dependencies
from app.workers.job_runner import process_job

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _load_rpa_request(**overrides) -> AutomationJobRequest:
    payload = json.loads((FIXTURES_DIR / "job_radicacion.request.json").read_text(encoding="utf-8"))
    payload.update(overrides)
    return AutomationJobRequest.model_validate(payload)


class RecordingCallbackService:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def send_event(self, **kwargs: Any) -> None:
        self.calls.append({"kind": "event", **kwargs})

    async def send_final_event(self, **kwargs: Any) -> None:
        self.calls.append({"kind": "final", **kwargs})


class StubEvidenceService:
    async def download_primary_attachment(self, **kwargs) -> str:
        adjunto = kwargs["adjunto"]
        job_uuid = kwargs["job_uuid"]
        incapacidad_uuid = kwargs["incapacidad_uuid"]
        return f"/tmp/{incapacidad_uuid}/{job_uuid}/{adjunto.nombre_original}"

    async def download_all_attachments(self, **kwargs) -> list[str]:
        paths: list[str] = []
        for adjunto in kwargs["adjuntos"]:
            path = await self.download_primary_attachment(
                job_uuid=kwargs["job_uuid"],
                incapacidad_uuid=kwargs["incapacidad_uuid"],
                adjunto=adjunto,
            )
            paths.append(path)
        return paths


class FailingEvidenceService:
    async def download_primary_attachment(self, **kwargs) -> str:
        raise BusinessRuleError(
            code="ATTACHMENT_DOWNLOAD_FAILED",
            safe_detail="No fue posible descargar el adjunto desde la URL temporal",
            retryable=True,
            user_action_required=True,
        )

    async def download_all_attachments(self, **kwargs) -> list[str]:
        raise BusinessRuleError(
            code="ATTACHMENT_DOWNLOAD_FAILED",
            safe_detail="No fue posible descargar el adjunto desde la URL temporal",
            retryable=True,
            user_action_required=True,
        )


def _build_rpa_deps(
    callback_service: RecordingCallbackService,
    *,
    evidence_service: StubEvidenceService | FailingEvidenceService | None = None,
) -> JobRunnerDependencies:
    return build_job_runner_dependencies(
        callback_service=callback_service,  # type: ignore[arg-type]
        evidence_service=evidence_service or StubEvidenceService(),
    )


@pytest.mark.asyncio
async def test_eps_radicacion_emits_callbacks_in_order():
    callback_service = RecordingCallbackService()
    deps = _build_rpa_deps(callback_service)

    await process_job(_load_rpa_request(), callback_service, deps)  # type: ignore[arg-type]

    events = [call["event"] for call in callback_service.calls if call["kind"] == "event"]
    finals = [call for call in callback_service.calls if call["kind"] == "final"]

    assert events == [
        JobEvent.JOB_RECEIVED,
        JobEvent.RPA_STARTED,
        JobEvent.EVIDENCE_CAPTURED,
        JobEvent.RPA_FINISHED,
    ]
    assert len(finals) == 1
    assert finals[0]["event"] == JobEvent.JOB_COMPLETED
    assert finals[0]["status"] == JobStatus.SUCCESS
    assert finals[0]["progress"] == 100


@pytest.mark.asyncio
async def test_eps_radicacion_final_callback_includes_radicacion_result():
    callback_service = RecordingCallbackService()
    deps = _build_rpa_deps(callback_service)

    await process_job(_load_rpa_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["result"]["radicacion"]["numero_radicado"] == "RAD-123456"
    assert final_call["result"]["radicacion"]["eps"] == "SANITAS"
    assert len(final_call["evidences"]) == 1


@pytest.mark.asyncio
async def test_solicitud_transcripcion_sets_estado_sugerido():
    callback_service = RecordingCallbackService()
    deps = _build_rpa_deps(callback_service)
    payload = json.loads((FIXTURES_DIR / "job_radicacion.request.json").read_text(encoding="utf-8"))
    payload["job"]["type"] = "solicitud_transcripcion"
    request = AutomationJobRequest.model_validate(payload)

    await process_job(request, callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["result"]["radicacion"]["estado_sugerido"] == "transcripcion_solicitada"
    assert final_call["result"]["radicacion"]["numero_radicado"] == "SOL-123456"


@pytest.mark.asyncio
async def test_rpa_portal_failure_emits_job_failed_with_evidence():
    callback_service = RecordingCallbackService()
    deps = _build_rpa_deps(callback_service)
    request = _load_rpa_request()
    assert request.radicacion is not None
    request = request.model_copy(
        update={
            "radicacion": request.radicacion.model_copy(update={"credencial_ref": "cred-portal-fail"}),
        }
    )

    await process_job(request, callback_service, deps)  # type: ignore[arg-type]

    events = [call["event"] for call in callback_service.calls if call["kind"] == "event"]
    final_call = next(call for call in callback_service.calls if call["kind"] == "final")

    assert JobEvent.RPA_STARTED in events
    assert JobEvent.EVIDENCE_CAPTURED in events
    assert JobEvent.RPA_FINISHED not in events
    assert final_call["event"] == JobEvent.JOB_FAILED
    assert final_call["error"]["code"] == "EPS_PORTAL_UNAVAILABLE"
    assert len(final_call["evidences"]) == 1


@pytest.mark.asyncio
async def test_rpa_invalid_credentials_emits_job_failed_without_evidence():
    callback_service = RecordingCallbackService()
    deps = _build_rpa_deps(callback_service)
    request = _load_rpa_request()
    assert request.radicacion is not None
    request = request.model_copy(
        update={
            "radicacion": request.radicacion.model_copy(update={"credencial_ref": "cred-invalid"}),
        }
    )

    await process_job(request, callback_service, deps)  # type: ignore[arg-type]

    events = [call["event"] for call in callback_service.calls if call["kind"] == "event"]
    final_call = next(call for call in callback_service.calls if call["kind"] == "final")

    assert events == [JobEvent.JOB_RECEIVED, JobEvent.RPA_STARTED]
    assert final_call["event"] == JobEvent.JOB_FAILED
    assert final_call["error"]["code"] == "EPS_CREDENTIALS_INVALID"
    assert final_call["evidences"] == []


@pytest.mark.asyncio
async def test_rpa_attachment_download_failure_emits_job_failed_before_rpa_started():
    callback_service = RecordingCallbackService()
    deps = _build_rpa_deps(callback_service, evidence_service=FailingEvidenceService())

    await process_job(_load_rpa_request(), callback_service, deps)  # type: ignore[arg-type]

    events = [call["event"] for call in callback_service.calls if call["kind"] == "event"]
    final_call = next(call for call in callback_service.calls if call["kind"] == "final")

    assert events == [JobEvent.JOB_RECEIVED]
    assert JobEvent.RPA_STARTED not in events
    assert final_call["event"] == JobEvent.JOB_FAILED
    assert final_call["error"]["code"] == "ATTACHMENT_DOWNLOAD_FAILED"


@pytest.mark.asyncio
async def test_rpa_flow_not_supported_emits_job_failed():
    callback_service = RecordingCallbackService()
    deps = _build_rpa_deps(callback_service)
    payload = json.loads((FIXTURES_DIR / "job_radicacion.request.json").read_text(encoding="utf-8"))
    payload["job"]["type"] = "solicitud_transcripcion"
    payload["radicacion"]["eps_code"] = "SURA"
    payload["radicacion"]["adapter_key"] = "sura"
    payload["radicacion"]["max_file_size_kb"] = 4096
    request = AutomationJobRequest.model_validate(payload)

    await process_job(request, callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["error"]["code"] == "EPS_FLOW_NOT_SUPPORTED"
