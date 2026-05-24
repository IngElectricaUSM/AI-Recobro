from app.domain.enums import RiskOverallStatus, Severity
from app.domain.models import EpsRules
from app.domain.rules import OCR_LOW_CONFIDENCE_THRESHOLD
from app.schemas.callbacks import AdresResult, OcrResult, RethusResult, RiskAlert, RiskAssessment
from app.schemas.requests import AdjuntoPayload
from app.services.recommendation_service import RecommendationService


class RiskService:
    def __init__(self, recommendation_service: RecommendationService) -> None:
        self._recommendation_service = recommendation_service

    def evaluate_risk_and_recommendations(
        self,
        ocr: OcrResult,
        adres: AdresResult | None,
        rethus: RethusResult | None,
        attachments: list[AdjuntoPayload],
        eps_rules: EpsRules,
    ) -> RiskAssessment:
        alerts: list[RiskAlert] = []
        alerts.extend(self._evaluate_ocr(ocr))
        alerts.extend(self._evaluate_adres(adres))
        alerts.extend(self._evaluate_rethus(rethus))
        alerts.extend(self._evaluate_attachments(attachments, eps_rules))
        alerts.extend(self._evaluate_eps_rules(eps_rules))

        alerts = self._attach_recommendations(alerts)
        overall_status = self._compute_overall_status(alerts)
        return RiskAssessment(overall_status=overall_status, alerts=alerts)

    def _evaluate_ocr(self, ocr: OcrResult) -> list[RiskAlert]:
        alerts: list[RiskAlert] = []

        if ocr.confidence is not None and ocr.confidence < OCR_LOW_CONFIDENCE_THRESHOLD:
            alerts.append(self._build_alert("OCR_LOW_CONFIDENCE"))

        if ocr.fields.fecha_inicio is None:
            alerts.append(self._build_alert("MISSING_START_DATE"))

        if ocr.fields.diagnostico is None or not ocr.fields.diagnostico.strip():
            alerts.append(self._build_alert("MISSING_DIAGNOSIS"))

        if self._is_date_range_inconsistent(ocr):
            alerts.append(self._build_alert("DATE_RANGE_INCONSISTENT"))

        return alerts

    def _evaluate_adres(self, adres: AdresResult | None) -> list[RiskAlert]:
        if adres is None or adres.status in {"not_executed", "skipped"}:
            return []

        alerts: list[RiskAlert] = []
        if adres.status == "error":
            alerts.append(self._build_alert("ADRES_UNAVAILABLE"))
        elif adres.matches_document_eps is False:
            alerts.append(self._build_alert("EPS_MISMATCH_ADRES"))
        return alerts

    def _evaluate_rethus(self, rethus: RethusResult | None) -> list[RiskAlert]:
        if rethus is None or rethus.status in {"not_executed", "skipped"}:
            return []

        alerts: list[RiskAlert] = []
        if rethus.status == "error":
            alerts.append(self._build_alert("RETHUS_NOT_FOUND"))
        elif rethus.status == "success" and rethus.rethus != "VALIDADO":
            alerts.append(self._build_alert("RETHUS_NOT_FOUND"))
        return alerts

    def _evaluate_attachments(
        self,
        attachments: list[AdjuntoPayload],
        eps_rules: EpsRules,
    ) -> list[RiskAlert]:
        alerts: list[RiskAlert] = []

        for attachment in attachments:
            if attachment.size_kb > eps_rules.max_file_size_kb:
                alerts.append(self._build_alert("FILE_SIZE_EXCEEDED"))
                break

        if eps_rules.required_attachment_types:
            present_types = {attachment.tipo for attachment in attachments}
            missing_types = set(eps_rules.required_attachment_types) - present_types
            if missing_types:
                alerts.append(self._build_alert("MISSING_REQUIRED_ATTACHMENT"))

        return alerts

    def _evaluate_eps_rules(self, eps_rules: EpsRules) -> list[RiskAlert]:
        alerts: list[RiskAlert] = []
        if not eps_rules.active:
            alerts.append(self._build_alert("EPS_ADAPTER_NOT_FOUND"))
        return alerts

    def evaluate_extraction_warnings(self, warnings: list[str]) -> list[RiskAlert]:
        """Convierte warnings de FieldExtractionService en alertas de riesgo."""
        warning_to_alert = {
            "MISSING_START_DATE": "MISSING_START_DATE",
            "MISSING_WORKER_DOCUMENT": "MISSING_WORKER_DOCUMENT",
        }
        alerts = [
            self._build_alert(warning_to_alert[warning])
            for warning in warnings
            if warning in warning_to_alert
        ]
        return self._attach_recommendations(alerts)

    def build_assessment(self, alerts: list[RiskAlert]) -> RiskAssessment:
        return RiskAssessment(
            overall_status=self._compute_overall_status(alerts),
            alerts=alerts,
        )

    def merge_assessments(
        self,
        primary: RiskAssessment,
        additional_alerts: list[RiskAlert],
    ) -> RiskAssessment:
        seen_codes = {alert.code for alert in primary.alerts}
        merged_alerts = list(primary.alerts)
        for alert in additional_alerts:
            if alert.code not in seen_codes:
                merged_alerts.append(alert)
                seen_codes.add(alert.code)
        return self.build_assessment(merged_alerts)

    def _build_alert(self, alert_code: str) -> RiskAlert:
        definition = self._recommendation_service.get_alert_definition(alert_code)
        if definition is None:
            msg = f"Definición de alerta no encontrada: {alert_code}"
            raise ValueError(msg)

        return RiskAlert(
            code=alert_code,
            severity=definition.severity,
            message=definition.message,
            source=definition.source,
            blocking=definition.blocking,
            recommendation=None,
        )

    def _attach_recommendations(self, alerts: list[RiskAlert]) -> list[RiskAlert]:
        enriched_alerts: list[RiskAlert] = []
        for alert in alerts:
            recommendation = None
            if self._recommendation_service.should_attach_recommendation(alert.severity):
                recommendation = self._recommendation_service.build_for_alert(alert.code)
            enriched_alerts.append(alert.model_copy(update={"recommendation": recommendation}))
        return enriched_alerts

    def _compute_overall_status(self, alerts: list[RiskAlert]) -> RiskOverallStatus:
        if not alerts:
            return RiskOverallStatus.SIN_ALERTAS

        if any(alert.severity == Severity.CRITICAL for alert in alerts):
            return RiskOverallStatus.EN_RIESGO

        if any(alert.blocking for alert in alerts):
            return RiskOverallStatus.BLOQUEADO

        if any(alert.severity == Severity.WARNING for alert in alerts):
            return RiskOverallStatus.REQUIERE_REVISION

        return RiskOverallStatus.SIN_ALERTAS

    @staticmethod
    def _is_date_range_inconsistent(ocr: OcrResult) -> bool:
        fields = ocr.fields
        if fields.fecha_inicio is None or fields.fecha_fin is None:
            return False

        if fields.fecha_fin < fields.fecha_inicio:
            return True

        if fields.dias_incapacidad is None:
            return False

        expected_days = (fields.fecha_fin - fields.fecha_inicio).days + 1
        return fields.dias_incapacidad != expected_days
