from dataclasses import dataclass

from app.domain.enums import RecommendationActionType, Severity
from app.schemas.callbacks import Recommendation


@dataclass(frozen=True)
class AlertDefinition:
    severity: Severity
    message: str
    source: str
    blocking: bool
    recommendation: Recommendation | None


_ALERT_DEFINITIONS: dict[str, AlertDefinition] = {
    "OCR_LOW_CONFIDENCE": AlertDefinition(
        severity=Severity.WARNING,
        message="La confianza global del OCR es baja; revise la calidad del documento.",
        source="ocr_service",
        blocking=False,
        recommendation=Recommendation(
            code="IMPROVE_DOCUMENT_CLARITY",
            message=(
                "Cargar una versión más clara o legible del documento antes de continuar "
                "con la validación."
            ),
            action_type=RecommendationActionType.IMPROVE_DOCUMENT_QUALITY,
            user_action_required=True,
        ),
    ),
    "MISSING_START_DATE": AlertDefinition(
        severity=Severity.BLOCKING,
        message="No se detectó la fecha de inicio de la incapacidad en el documento.",
        source="ocr_service",
        blocking=True,
        recommendation=Recommendation(
            code="CORRECT_START_DATE",
            message=(
                "Revisar y corregir la fecha de inicio de la incapacidad antes de continuar."
            ),
            action_type=RecommendationActionType.CORRECT_DATA,
            user_action_required=True,
        ),
    ),
    "MISSING_WORKER_DOCUMENT": AlertDefinition(
        severity=Severity.BLOCKING,
        message="No se detectó el documento del trabajador en el OCR.",
        source="ocr_service",
        blocking=True,
        recommendation=Recommendation(
            code="CORRECT_WORKER_DOCUMENT",
            message=(
                "Verificar y corregir el número de documento del trabajador en el caso "
                "antes de continuar."
            ),
            action_type=RecommendationActionType.CORRECT_DATA,
            user_action_required=True,
        ),
    ),
    "EPS_MISMATCH_ADRES": AlertDefinition(
        severity=Severity.WARNING,
        message="La EPS detectada en el documento no coincide con la EPS validada en ADRES.",
        source="adres_service",
        blocking=False,
        recommendation=Recommendation(
            code="REVIEW_EPS_BEFORE_RADICATION",
            message=(
                "Revisar la EPS antes de radicar. Si ADRES confirma una EPS diferente, "
                "usar la EPS validada para reducir riesgo de rechazo."
            ),
            action_type=RecommendationActionType.MANUAL_VALIDATION,
            user_action_required=True,
        ),
    ),
    "ADRES_UNAVAILABLE": AlertDefinition(
        severity=Severity.WARNING,
        message="No fue posible consultar ADRES en este momento.",
        source="adres_service",
        blocking=False,
        recommendation=Recommendation(
            code="RETRY_ADRES_LATER",
            message="Reintentar la validación ADRES más tarde o validar manualmente la EPS.",
            action_type=RecommendationActionType.RETRY_LATER,
            user_action_required=False,
        ),
    ),
    "RETHUS_NOT_FOUND": AlertDefinition(
        severity=Severity.WARNING,
        message="No fue posible validar el médico en RETHUS.",
        source="rethus_service",
        blocking=False,
        recommendation=Recommendation(
            code="MANUALLY_VALIDATE_DOCTOR",
            message=(
                "Validar manualmente los datos del médico o solicitar soporte adicional "
                "antes de radicar."
            ),
            action_type=RecommendationActionType.MANUAL_VALIDATION,
            user_action_required=True,
        ),
    ),
    "MISSING_DIAGNOSIS": AlertDefinition(
        severity=Severity.WARNING,
        message="No se detectó diagnóstico en el documento.",
        source="ocr_service",
        blocking=False,
        recommendation=Recommendation(
            code="UPLOAD_DIAGNOSIS_SUPPORT",
            message=(
                "Verificar el diagnóstico en el documento o adjuntar soporte adicional "
                "si es legible parcialmente."
            ),
            action_type=RecommendationActionType.UPLOAD_SUPPORT,
            user_action_required=True,
        ),
    ),
    "DATE_RANGE_INCONSISTENT": AlertDefinition(
        severity=Severity.BLOCKING,
        message="Las fechas o días de incapacidad presentan inconsistencias.",
        source="ocr_service",
        blocking=True,
        recommendation=Recommendation(
            code="REVIEW_INCAPACITY_DATES",
            message=(
                "Revisar y corregir las fechas y días de incapacidad para que sean "
                "consistentes entre sí."
            ),
            action_type=RecommendationActionType.CORRECT_DATA,
            user_action_required=True,
        ),
    ),
    "FILE_SIZE_EXCEEDED": AlertDefinition(
        severity=Severity.BLOCKING,
        message="El archivo supera el tamaño máximo permitido por la EPS.",
        source="eps_rules",
        blocking=True,
        recommendation=Recommendation(
            code="COMPRESS_OR_REUPLOAD_FILE",
            message=(
                "Comprimir el archivo o cargar una versión más liviana antes de intentar "
                "la radicación."
            ),
            action_type=RecommendationActionType.COMPRESS_FILE,
            user_action_required=True,
        ),
    ),
    "MISSING_REQUIRED_ATTACHMENT": AlertDefinition(
        severity=Severity.BLOCKING,
        message="Faltan adjuntos requeridos para la EPS.",
        source="eps_rules",
        blocking=True,
        recommendation=Recommendation(
            code="UPLOAD_REQUIRED_ATTACHMENT",
            message="Cargar los soportes requeridos antes de continuar con el proceso.",
            action_type=RecommendationActionType.UPLOAD_SUPPORT,
            user_action_required=True,
        ),
    ),
    "EPS_ADAPTER_NOT_FOUND": AlertDefinition(
        severity=Severity.BLOCKING,
        message="No existe adaptador activo para la EPS indicada.",
        source="eps_adapter",
        blocking=True,
        recommendation=Recommendation(
            code="CONTACT_EPS_OR_CHANGE_EPS",
            message=(
                "Contactar al equipo de soporte o verificar la EPS del caso antes de "
                "intentar radicar."
            ),
            action_type=RecommendationActionType.CONTACT_EPS,
            user_action_required=True,
        ),
    ),
    "EPS_PORTAL_UNAVAILABLE": AlertDefinition(
        severity=Severity.BLOCKING,
        message="El portal EPS no respondió dentro del tiempo esperado.",
        source="eps_adapter",
        blocking=True,
        recommendation=Recommendation(
            code="RETRY_EPS_PORTAL_LATER",
            message="Reintentar la radicación más tarde cuando el portal EPS esté disponible.",
            action_type=RecommendationActionType.RETRY_LATER,
            user_action_required=False,
        ),
    ),
    "EPS_CREDENTIALS_INVALID": AlertDefinition(
        severity=Severity.BLOCKING,
        message="Las credenciales EPS no son válidas para el portal.",
        source="eps_adapter",
        blocking=True,
        recommendation=Recommendation(
            code="UPDATE_EPS_CREDENTIALS",
            message=(
                "Actualizar o verificar las credenciales EPS con el administrador antes "
                "de reintentar."
            ),
            action_type=RecommendationActionType.CONTACT_EPS,
            user_action_required=True,
        ),
    ),
}


class RecommendationService:
    def build_for_alert(self, alert_code: str) -> Recommendation | None:
        definition = _ALERT_DEFINITIONS.get(alert_code)
        if definition is None:
            return None
        return definition.recommendation

    def get_alert_definition(self, alert_code: str) -> AlertDefinition | None:
        return _ALERT_DEFINITIONS.get(alert_code)

    def should_attach_recommendation(self, severity: Severity) -> bool:
        return severity in {Severity.BLOCKING, Severity.CRITICAL, Severity.WARNING}
