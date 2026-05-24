from datetime import date

import pytest

from app.domain.enums import RiskOverallStatus, Severity
from app.domain.models import EpsRules
from app.schemas.callbacks import AdresResult, OcrFields, OcrResult, RethusResult
from app.schemas.requests import AdjuntoPayload
from app.services.recommendation_service import RecommendationService
from app.services.risk_service import RiskService

RISK_SERVICE = RiskService(RecommendationService())


def _processed_ocr(*, confidence: float = 0.91, **field_overrides) -> OcrResult:
    fields = OcrFields(
        fecha_inicio=date(2026, 5, 1),
        fecha_fin=date(2026, 5, 5),
        dias_incapacidad=5,
        eps_detectada="SANITAS",
        diagnostico="LUMBAGO NO ESPECIFICADO",
        medico_nombre="ANA RODRIGUEZ",
        registro_medico="RM12345",
    )
    fields = fields.model_copy(update=field_overrides)
    return OcrResult(status="processed", confidence=confidence, fields=fields)


def _attachment(size_kb: int = 850, tipo: str = "CERTIFICADO_INCAPACIDAD") -> AdjuntoPayload:
    return AdjuntoPayload(
        tipo=tipo,
        archivo_id=1001,
        nombre_original="incapacidad.pdf",
        mime_type="application/pdf",
        size_kb=size_kb,
        url_temporal="https://storage-temporal.example.com/signed-url",
    )


def _eps_rules(**overrides) -> EpsRules:
    defaults = {"eps_code": "SANITAS", "max_file_size_kb": 12000, "active": True}
    defaults.update(overrides)
    return EpsRules(**defaults)


def test_clean_case_returns_sin_alertas():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=AdresResult(status="success", eps_encontrada="SANITAS", matches_document_eps=True),
        rethus=RethusResult(status="success", rethus="VALIDADO", medico_nombre="ANA RODRIGUEZ"),
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    assert assessment.overall_status == RiskOverallStatus.SIN_ALERTAS
    assert assessment.alerts == []


def test_low_confidence_generates_ocr_low_confidence_alert():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(confidence=0.50),
        adres=None,
        rethus=None,
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "OCR_LOW_CONFIDENCE")
    assert alert.severity == Severity.WARNING
    assert alert.blocking is False
    assert alert.recommendation is not None
    assert alert.recommendation.code == "IMPROVE_DOCUMENT_CLARITY"


def test_missing_start_date_generates_blocking_alert_with_recommendation():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(fecha_inicio=None),
        adres=None,
        rethus=None,
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "MISSING_START_DATE")
    assert alert.severity == Severity.BLOCKING
    assert alert.blocking is True
    assert alert.recommendation is not None
    assert alert.recommendation.code == "CORRECT_START_DATE"
    assert assessment.overall_status == RiskOverallStatus.BLOQUEADO


def test_eps_mismatch_adres_generates_warning_with_spec_recommendation():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=AdresResult(status="success", eps_encontrada="SURA", matches_document_eps=False),
        rethus=None,
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "EPS_MISMATCH_ADRES")
    assert alert.recommendation is not None
    assert alert.recommendation.code == "REVIEW_EPS_BEFORE_RADICATION"


def test_adres_unavailable_generates_warning_with_spec_recommendation():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=AdresResult(status="error", message="ADRES validation failed"),
        rethus=None,
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "ADRES_UNAVAILABLE")
    assert alert.recommendation is not None
    assert alert.recommendation.code == "RETRY_ADRES_LATER"


def test_adres_skipped_does_not_generate_adres_alerts():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=AdresResult(
            status="skipped",
            message="ADRES validation skipped because required data is missing",
        ),
        rethus=None,
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    assert not any(alert.code.startswith("ADRES") or alert.code == "EPS_MISMATCH_ADRES" for alert in assessment.alerts)


def test_rethus_not_executed_does_not_generate_rethus_alert():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=None,
        rethus=RethusResult(status="not_executed"),
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    assert not any(alert.code == "RETHUS_NOT_FOUND" for alert in assessment.alerts)


def test_rethus_not_found_generates_warning_with_spec_recommendation():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=None,
        rethus=RethusResult(
            status="success",
            rethus="NO_ENCONTRADO",
            medico_nombre="ANA RODRIGUEZ",
            registro_medico="RM99999",
        ),
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "RETHUS_NOT_FOUND")
    assert alert.recommendation is not None
    assert alert.recommendation.code == "MANUALLY_VALIDATE_DOCTOR"


def test_rethus_error_generates_warning_with_spec_recommendation():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=None,
        rethus=RethusResult(
            status="error",
            medico_nombre="ANA RODRIGUEZ",
            registro_medico="RM12345",
            message="RETHUS validation failed",
        ),
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "RETHUS_NOT_FOUND")
    assert alert.recommendation is not None
    assert alert.recommendation.code == "MANUALLY_VALIDATE_DOCTOR"


def test_rethus_skipped_does_not_generate_rethus_alert():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=None,
        rethus=RethusResult(
            status="skipped",
            message="RETHUS validation skipped because required doctor data is missing",
        ),
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    assert not any(alert.code == "RETHUS_NOT_FOUND" for alert in assessment.alerts)


def test_file_size_exceeded_generates_blocking_alert():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=None,
        rethus=None,
        attachments=[_attachment(size_kb=13000)],
        eps_rules=_eps_rules(max_file_size_kb=12000),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "FILE_SIZE_EXCEEDED")
    assert alert.recommendation is not None
    assert alert.recommendation.code == "COMPRESS_OR_REUPLOAD_FILE"


def test_missing_required_attachment_generates_blocking_alert():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=None,
        rethus=None,
        attachments=[_attachment(tipo="CERTIFICADO_INCAPACIDAD")],
        eps_rules=_eps_rules(required_attachment_types=["CERTIFICADO_INCAPACIDAD", "SOPORTE_ADICIONAL"]),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "MISSING_REQUIRED_ATTACHMENT")
    assert alert.blocking is True
    assert alert.recommendation is not None


def test_date_range_inconsistent_when_days_do_not_match():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(dias_incapacidad=10),
        adres=None,
        rethus=None,
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    assert any(alert.code == "DATE_RANGE_INCONSISTENT" for alert in assessment.alerts)


def test_inactive_eps_rules_generate_adapter_not_found():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(),
        adres=None,
        rethus=None,
        attachments=[_attachment()],
        eps_rules=_eps_rules(active=False),
    )

    alert = next(alert for alert in assessment.alerts if alert.code == "EPS_ADAPTER_NOT_FOUND")
    assert alert.blocking is True


def test_warnings_only_case_returns_requiere_revision():
    assessment = RISK_SERVICE.evaluate_risk_and_recommendations(
        ocr=_processed_ocr(confidence=0.50, diagnostico=None),
        adres=None,
        rethus=None,
        attachments=[_attachment()],
        eps_rules=_eps_rules(),
    )

    assert assessment.overall_status == RiskOverallStatus.REQUIERE_REVISION


def test_evaluate_extraction_warnings_maps_worker_document():
    alerts = RISK_SERVICE.evaluate_extraction_warnings(["MISSING_WORKER_DOCUMENT"])

    assert len(alerts) == 1
    assert alerts[0].code == "MISSING_WORKER_DOCUMENT"
    assert alerts[0].recommendation is not None
    assert alerts[0].recommendation.code == "CORRECT_WORKER_DOCUMENT"
