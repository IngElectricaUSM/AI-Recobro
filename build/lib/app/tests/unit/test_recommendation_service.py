import pytest

from app.domain.enums import RecommendationActionType, Severity
from app.services.recommendation_service import RecommendationService

SERVICE = RecommendationService()

MINIMUM_ALERT_CODES = [
    "OCR_LOW_CONFIDENCE",
    "MISSING_START_DATE",
    "MISSING_WORKER_DOCUMENT",
    "EPS_MISMATCH_ADRES",
    "ADRES_UNAVAILABLE",
    "RETHUS_NOT_FOUND",
    "MISSING_DIAGNOSIS",
    "DATE_RANGE_INCONSISTENT",
    "FILE_SIZE_EXCEEDED",
    "MISSING_REQUIRED_ATTACHMENT",
    "EPS_ADAPTER_NOT_FOUND",
    "EPS_PORTAL_UNAVAILABLE",
    "EPS_CREDENTIALS_INVALID",
]


@pytest.mark.parametrize("alert_code", MINIMUM_ALERT_CODES)
def test_build_for_alert_returns_recommendation_for_minimum_codes(alert_code: str):
    recommendation = SERVICE.build_for_alert(alert_code)
    assert recommendation is not None
    assert recommendation.code
    assert recommendation.message
    assert recommendation.action_type
    assert isinstance(recommendation.user_action_required, bool)


def test_eps_mismatch_recommendation_matches_spec():
    recommendation = SERVICE.build_for_alert("EPS_MISMATCH_ADRES")
    assert recommendation is not None
    assert recommendation.code == "REVIEW_EPS_BEFORE_RADICATION"
    assert recommendation.action_type == RecommendationActionType.MANUAL_VALIDATION
    assert recommendation.user_action_required is True
    assert "ADRES" in recommendation.message


def test_file_size_exceeded_recommendation_matches_spec():
    recommendation = SERVICE.build_for_alert("FILE_SIZE_EXCEEDED")
    assert recommendation is not None
    assert recommendation.code == "COMPRESS_OR_REUPLOAD_FILE"
    assert recommendation.action_type == RecommendationActionType.COMPRESS_FILE
    assert "Comprimir" in recommendation.message


def test_rethus_not_found_recommendation_matches_spec():
    recommendation = SERVICE.build_for_alert("RETHUS_NOT_FOUND")
    assert recommendation is not None
    assert recommendation.code == "MANUALLY_VALIDATE_DOCTOR"
    assert recommendation.action_type == RecommendationActionType.MANUAL_VALIDATION
    assert "médico" in recommendation.message.lower()


def test_recommendations_do_not_promise_recovery():
    forbidden_terms = ("garantiza", "garantizado", "recobro efectivo", "pago asegurado")
    for alert_code in MINIMUM_ALERT_CODES:
        recommendation = SERVICE.build_for_alert(alert_code)
        assert recommendation is not None
        message = recommendation.message.lower()
        for term in forbidden_terms:
            assert term not in message


def test_blocking_alerts_have_actionable_recommendations():
    for alert_code in MINIMUM_ALERT_CODES:
        definition = SERVICE.get_alert_definition(alert_code)
        assert definition is not None
        if definition.severity in {Severity.BLOCKING, Severity.CRITICAL}:
            recommendation = SERVICE.build_for_alert(alert_code)
            assert recommendation is not None
            assert recommendation.message
            assert recommendation.action_type
