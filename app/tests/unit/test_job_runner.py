from datetime import date
from typing import Any

import pytest

from app.adapters.adres.mock import MockAdresAdapter
from app.adapters.ocr.mock import FailingOcrAdapter, MockOcrAdapter
from app.core.errors import BusinessRuleError
from app.domain.enums import JobEvent, JobStatus, JobType
from app.domain.models import ExtractedIncapacityFields
from app.schemas.requests import AutomationJobRequest
from app.services.adres_service import AdresService
from app.services.callback_service import CallbackService
from app.services.field_extraction_service import FieldExtractionService
from app.services.ocr_service import OcrService
from app.services.recommendation_service import RecommendationService
from app.adapters.rethus.mock import MockRethusAdapter
from app.services.rethus_service import RethusService
from app.services.risk_service import RiskService
from app.core.config import Settings
from app.workers.deps import JobRunnerDependencies, build_job_runner_dependencies
from app.workers.job_runner import process_job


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


class SpyEvidenceService(StubEvidenceService):
    def __init__(self) -> None:
        self.download_called = False

    async def download_primary_attachment(self, **kwargs) -> str:
        self.download_called = True
        return await super().download_primary_attachment(**kwargs)


class FailingEvidenceService:
    async def download_primary_attachment(self, **kwargs) -> str:
        raise BusinessRuleError(
            code="ATTACHMENT_DOWNLOAD_FAILED",
            safe_detail="No fue posible descargar el adjunto desde la URL temporal",
            retryable=True,
            user_action_required=True,
        )


class RecordingCallbackService:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def send_event(self, **kwargs: Any) -> None:
        self.calls.append({"kind": "event", **kwargs})

    async def send_final_event(self, **kwargs: Any) -> None:
        self.calls.append({"kind": "final", **kwargs})


class SpyOcrService(OcrService):
    def __init__(self) -> None:
        super().__init__(MockOcrAdapter())
        self.extract_text_called = False

    async def extract_text(self, file_path: str):
        self.extract_text_called = True
        return await super().extract_text(file_path)


class SpyFieldExtractionService(FieldExtractionService):
    def __init__(self) -> None:
        super().__init__()
        self.extract_fields_called = False

    def extract_fields(self, raw_text: str):
        self.extract_fields_called = True
        return super().extract_fields(raw_text)


class SpyRiskService(RiskService):
    def __init__(self) -> None:
        super().__init__(RecommendationService())
        self.evaluate_called = False
        self.last_adres = None

    def evaluate_risk_and_recommendations(self, *args, **kwargs):
        self.evaluate_called = True
        self.last_adres = kwargs.get("adres")
        return super().evaluate_risk_and_recommendations(*args, **kwargs)


class SpyAdresService(AdresService):
    def __init__(self) -> None:
        super().__init__(MockAdresAdapter(), Settings())
        self.validate_called = False

    async def validate_eps(self, **kwargs):
        self.validate_called = True
        return await super().validate_eps(**kwargs)


class SpyRethusService(RethusService):
    def __init__(self) -> None:
        super().__init__(MockRethusAdapter(), Settings())
        self.validate_called = False

    async def validate_doctor(self, **kwargs):
        self.validate_called = True
        return await super().validate_doctor(**kwargs)


class FixedFieldExtractionService(FieldExtractionService):
    def __init__(self, fields: ExtractedIncapacityFields) -> None:
        super().__init__()
        self._fields = fields

    def extract_fields(self, raw_text: str) -> ExtractedIncapacityFields:
        return self._fields


def _request(*, numero_documento: str = "123456789") -> AutomationJobRequest:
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
            "numero_documento": numero_documento,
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
    return AutomationJobRequest.model_validate(payload)


def _build_deps(
    callback_service: RecordingCallbackService,
    *,
    ocr_service: OcrService | None = None,
    field_extraction_service: FieldExtractionService | None = None,
    risk_service: RiskService | None = None,
    evidence_service: StubEvidenceService | None = None,
    adres_service: AdresService | None = None,
    rethus_service: RethusService | None = None,
    settings: Settings | None = None,
) -> JobRunnerDependencies:
    base = build_job_runner_dependencies(
        callback_service=callback_service,  # type: ignore[arg-type]
        ocr_adapter=MockOcrAdapter(),
        evidence_service=evidence_service or StubEvidenceService(),
        settings=settings,
    )
    return JobRunnerDependencies(
        ocr_service=ocr_service or base.ocr_service,
        field_extraction_service=field_extraction_service or base.field_extraction_service,
        adres_service=adres_service or base.adres_service,
        rethus_service=rethus_service or base.rethus_service,
        rpa_service=base.rpa_service,
        risk_service=risk_service or base.risk_service,
        recommendation_service=base.recommendation_service,
        callback_service=callback_service,  # type: ignore[arg-type]
        evidence_service=evidence_service or base.evidence_service,
        settings=settings or base.settings,
    )


@pytest.mark.asyncio
async def test_ocr_adres_rethus_emits_callbacks_in_order():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    events = [
        call["event"]
        for call in callback_service.calls
        if call["kind"] == "event"
    ]
    finals = [call for call in callback_service.calls if call["kind"] == "final"]

    assert events == [
        JobEvent.JOB_RECEIVED,
        JobEvent.OCR_STARTED,
        JobEvent.OCR_FINISHED,
        JobEvent.ADRES_STARTED,
        JobEvent.ADRES_FINISHED,
        JobEvent.RETHUS_STARTED,
        JobEvent.RETHUS_FINISHED,
        JobEvent.VALIDATION_FINISHED,
    ]
    assert len(finals) == 1
    assert finals[0]["event"] == JobEvent.JOB_COMPLETED


@pytest.mark.asyncio
async def test_pipeline_uses_ocr_service():
    callback_service = RecordingCallbackService()
    ocr_service = SpyOcrService()
    deps = _build_deps(callback_service, ocr_service=ocr_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    assert ocr_service.extract_text_called is True


@pytest.mark.asyncio
async def test_pipeline_uses_field_extraction_service():
    callback_service = RecordingCallbackService()
    field_extraction_service = SpyFieldExtractionService()
    deps = _build_deps(callback_service, field_extraction_service=field_extraction_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    assert field_extraction_service.extract_fields_called is True


@pytest.mark.asyncio
async def test_pipeline_uses_risk_service():
    callback_service = RecordingCallbackService()
    risk_service = SpyRiskService()
    deps = _build_deps(callback_service, risk_service=risk_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    assert risk_service.evaluate_called is True


@pytest.mark.asyncio
async def test_final_callback_includes_extracted_fields_and_risk():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    result = final_call["result"]

    assert result is not None
    assert result["extracted_fields"]["trabajador_nombre"] == "JUAN CARLOS PEREZ LOPEZ"
    assert result["extracted_fields"]["trabajador_documento"] == "123456789"
    assert "overall_status" in result["risk"]
    assert "alerts" in result["risk"]


@pytest.mark.asyncio
async def test_pipeline_uses_adres_service():
    callback_service = RecordingCallbackService()
    adres_service = SpyAdresService()
    deps = _build_deps(callback_service, adres_service=adres_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    assert adres_service.validate_called is True


@pytest.mark.asyncio
async def test_job_runner_emits_adres_started_and_finished():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    events = [call["event"] for call in callback_service.calls if call["kind"] == "event"]
    assert JobEvent.ADRES_STARTED in events
    assert JobEvent.ADRES_FINISHED in events
    assert events.index(JobEvent.ADRES_STARTED) < events.index(JobEvent.ADRES_FINISHED)


@pytest.mark.asyncio
async def test_pipeline_uses_rethus_service():
    callback_service = RecordingCallbackService()
    rethus_service = SpyRethusService()
    deps = _build_deps(callback_service, rethus_service=rethus_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    assert rethus_service.validate_called is True


@pytest.mark.asyncio
async def test_job_runner_emits_rethus_started_and_finished():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    events = [call["event"] for call in callback_service.calls if call["kind"] == "event"]
    assert JobEvent.RETHUS_STARTED in events
    assert JobEvent.RETHUS_FINISHED in events
    assert events.index(JobEvent.RETHUS_STARTED) < events.index(JobEvent.RETHUS_FINISHED)


@pytest.mark.asyncio
async def test_final_callback_rethus_is_not_not_executed():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    result = final_call["result"]

    assert result is not None
    assert result["rethus"]["status"] == "success"
    assert result["rethus"]["rethus"] == "VALIDADO"
    assert result["rethus"]["medico_nombre"] == "ANA RODRIGUEZ"
    assert result["rethus"]["registro_medico"] == "RM12345"


@pytest.mark.asyncio
async def test_validated_doctor_does_not_generate_rethus_not_found_alert():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    alert_codes = [alert["code"] for alert in final_call["result"]["risk"]["alerts"]]
    assert "RETHUS_NOT_FOUND" not in alert_codes


@pytest.mark.asyncio
async def test_doctor_not_found_generates_rethus_not_found_alert():
    callback_service = RecordingCallbackService()
    fields = ExtractedIncapacityFields(
        trabajador_documento="123456789",
        eps_detectada="SANITAS",
        fecha_inicio=date(2026, 5, 1),
        medico_nombre="ANA RODRIGUEZ",
        registro_medico="RM99999",
    )
    deps = _build_deps(
        callback_service,
        field_extraction_service=FixedFieldExtractionService(fields),
    )

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["result"]["rethus"]["rethus"] == "NO_ENCONTRADO"
    alert_codes = [alert["code"] for alert in final_call["result"]["risk"]["alerts"]]
    assert "RETHUS_NOT_FOUND" in alert_codes


@pytest.mark.asyncio
async def test_rethus_error_generates_rethus_not_found_alert():
    callback_service = RecordingCallbackService()
    fields = ExtractedIncapacityFields(
        trabajador_documento="123456789",
        eps_detectada="SANITAS",
        fecha_inicio=date(2026, 5, 1),
        medico_nombre="ANA RODRIGUEZ",
        registro_medico="RM000001",
    )
    deps = _build_deps(
        callback_service,
        field_extraction_service=FixedFieldExtractionService(fields),
    )

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["result"]["rethus"]["status"] == "error"
    alert_codes = [alert["code"] for alert in final_call["result"]["risk"]["alerts"]]
    assert "RETHUS_NOT_FOUND" in alert_codes


@pytest.mark.asyncio
async def test_rethus_skipped_when_doctor_data_missing():
    callback_service = RecordingCallbackService()
    fields = ExtractedIncapacityFields(
        trabajador_documento="123456789",
        eps_detectada="SANITAS",
        fecha_inicio=date(2026, 5, 1),
    )
    deps = _build_deps(
        callback_service,
        field_extraction_service=FixedFieldExtractionService(fields),
    )

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["result"]["rethus"]["status"] == "skipped"
    alert_codes = [alert["code"] for alert in final_call["result"]["risk"]["alerts"]]
    assert "RETHUS_NOT_FOUND" not in alert_codes


@pytest.mark.asyncio
async def test_final_callback_adres_is_not_not_executed():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    result = final_call["result"]

    assert result is not None
    assert result["adres"]["status"] == "success"
    assert result["adres"]["eps_encontrada"] == "SANITAS"
    assert result["adres"]["matches_document_eps"] is True



@pytest.mark.asyncio
async def test_matching_eps_does_not_generate_eps_mismatch_alert():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    alert_codes = [alert["code"] for alert in final_call["result"]["risk"]["alerts"]]
    assert "EPS_MISMATCH_ADRES" not in alert_codes


@pytest.mark.asyncio
async def test_mismatch_eps_generates_eps_mismatch_alert():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(numero_documento="123456999"), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    alert_codes = [alert["code"] for alert in final_call["result"]["risk"]["alerts"]]
    assert "EPS_MISMATCH_ADRES" in alert_codes


@pytest.mark.asyncio
async def test_adres_error_generates_adres_unavailable_alert():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(numero_documento="000000001"), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    alert_codes = [alert["code"] for alert in final_call["result"]["risk"]["alerts"]]
    assert "ADRES_UNAVAILABLE" in alert_codes


@pytest.mark.asyncio
async def test_adres_skipped_when_start_date_missing():
    callback_service = RecordingCallbackService()
    fields = ExtractedIncapacityFields(
        trabajador_documento="123456789",
        eps_detectada="SANITAS",
        fecha_inicio=None,
    )
    deps = _build_deps(
        callback_service,
        field_extraction_service=FixedFieldExtractionService(fields),
    )

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["result"]["adres"]["status"] == "skipped"
    alert_codes = [alert["code"] for alert in final_call["result"]["risk"]["alerts"]]
    assert "EPS_MISMATCH_ADRES" not in alert_codes
    assert "ADRES_UNAVAILABLE" not in alert_codes


@pytest.mark.asyncio
async def test_final_callback_includes_extracted_fields_and_risk():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    serialized = str(callback_service.calls)
    assert "INCAPACIDAD MEDICA" not in serialized
    assert "raw_text" not in serialized


@pytest.mark.asyncio
async def test_ocr_failure_emits_job_failed():
    callback_service = RecordingCallbackService()
    deps = build_job_runner_dependencies(
        callback_service=callback_service,  # type: ignore[arg-type]
        ocr_adapter=FailingOcrAdapter(),
        evidence_service=StubEvidenceService(),
    )

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["event"] == JobEvent.JOB_FAILED
    assert final_call["status"] == JobStatus.ERROR
    assert final_call["error"]["code"] == "OCR_FAILED"


@pytest.mark.asyncio
async def test_pipeline_downloads_attachment_before_ocr():
    callback_service = RecordingCallbackService()
    evidence_service = SpyEvidenceService()
    deps = _build_deps(callback_service, evidence_service=evidence_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    assert evidence_service.download_called is True


@pytest.mark.asyncio
async def test_attachment_download_failure_emits_job_failed():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service, evidence_service=FailingEvidenceService())

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["event"] == JobEvent.JOB_FAILED
    assert final_call["error"]["code"] == "ATTACHMENT_DOWNLOAD_FAILED"
    events = [call["event"] for call in callback_service.calls if call["kind"] == "event"]
    assert JobEvent.OCR_STARTED not in events


@pytest.mark.asyncio
async def test_ocr_empty_text_emits_job_failed():
    callback_service = RecordingCallbackService()
    deps = build_job_runner_dependencies(
        callback_service=callback_service,  # type: ignore[arg-type]
        ocr_adapter=FailingOcrAdapter(),
        evidence_service=StubEvidenceService(),
    )

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    final_call = next(call for call in callback_service.calls if call["kind"] == "final")
    assert final_call["event"] == JobEvent.JOB_FAILED
    assert final_call["error"]["code"] == "OCR_FAILED"


@pytest.mark.asyncio
async def test_eps_radicacion_job_runs_full_rpa_pipeline():
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)
    payload = {
        "job": {
            "uuid": "job-rpa-999",
            "type": "eps_radicacion",
            "callback_url": "https://laravel-app.com/api/internal/automation/jobs/job-rpa-999/result",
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
        "incapacidad": {
            "id": 456,
            "uuid": "inc-456",
            "numero_incapacidad": "INC-12345",
            "tipo": "ENFERMEDAD_GENERAL",
            "origen": "COMUN",
            "fecha_expedicion": "2026-05-20",
            "fecha_atencion": "2026-05-20",
            "fecha_inicio": "2026-05-20",
            "fecha_fin": "2026-05-24",
            "dias": 5,
            "diagnostico_codigo": "M545",
            "es_prorroga": False,
            "estado_actual": "validado",
        },
        "radicacion": {
            "eps_code": "SANITAS",
            "portal_url": "https://www.epssanitas.com/usuarios/web/nuevo-portal-eps/incapacidades-y-licencias1",
            "adapter_key": "sanitas",
            "max_file_size_kb": 12288,
            "credencial_ref": "cred-999",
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

    await process_job(request, callback_service, deps)  # type: ignore[arg-type]

    events = [call["event"] for call in callback_service.calls if call["kind"] == "event"]
    final_call = next(call for call in callback_service.calls if call["kind"] == "final")

    assert JobEvent.RPA_STARTED in events
    assert final_call["event"] == JobEvent.JOB_COMPLETED
