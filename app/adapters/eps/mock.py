from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from app.core.errors import BusinessRuleError
from app.domain.enums import EvidenceType, JobType, Severity
from app.domain.rpa_models import RpaContext
from app.schemas.callbacks import ErrorPayload, EvidenceRef, RpaResult

MOCK_INVALID_CREDENTIAL_REF = "cred-invalid"
MOCK_PORTAL_FAIL_CREDENTIAL_REF = "cred-portal-fail"


def _flow_type_value(flow_type: JobType) -> Literal["eps_radicacion", "solicitud_transcripcion"]:
    if flow_type == JobType.SOLICITUD_TRANSCRIPCION:
        return "solicitud_transcripcion"
    return "eps_radicacion"


def _build_success_evidence(context: RpaContext) -> EvidenceRef:
    evidence_path = Path(context.workspace_path) / "final.png"
    evidence_path.write_bytes(b"mock-screenshot")
    return EvidenceRef(
        type=EvidenceType.SCREENSHOT_FINAL,
        storage_key=str(evidence_path),
        mime_type="image/png",
        captured_at=datetime.now(timezone.utc),
    )


class MockSanitasEpsAdapter:
    eps_code = "SANITAS"
    adapter_key = "sanitas"
    supported_flows = {JobType.EPS_RADICACION, JobType.SOLICITUD_TRANSCRIPCION}

    async def validate_preconditions(self, context: RpaContext) -> None:
        if not context.adjuntos:
            raise BusinessRuleError(
                code="MISSING_REQUIRED_ATTACHMENT",
                safe_detail="Faltan adjuntos requeridos para la EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )
        if context.radicacion.credencial_ref == MOCK_INVALID_CREDENTIAL_REF:
            raise BusinessRuleError(
                code="EPS_CREDENTIALS_INVALID",
                safe_detail="Las credenciales EPS no son válidas para el portal",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

    async def run(self, context: RpaContext) -> RpaResult:
        if context.radicacion.credencial_ref == MOCK_PORTAL_FAIL_CREDENTIAL_REF:
            screenshot = _build_success_evidence(context)
            return RpaResult(
                eps=self.eps_code,
                flow_type=_flow_type_value(context.flow_type),
                status="error",
                screenshot_final=screenshot,
                error=ErrorPayload(
                    code="EPS_PORTAL_UNAVAILABLE",
                    severity=Severity.BLOCKING,
                    source="eps_adapter",
                    retryable=True,
                    user_action_required=False,
                    safe_detail="El portal EPS no respondió dentro del tiempo esperado",
                ),
            )

        numero = "SOL-123456" if context.flow_type == JobType.SOLICITUD_TRANSCRIPCION else "RAD-123456"
        return RpaResult(
            eps=self.eps_code,
            flow_type=_flow_type_value(context.flow_type),
            status="success",
            numero_radicado=numero,
            screenshot_final=_build_success_evidence(context),
        )


class MockSuraEpsAdapter:
    eps_code = "SURA"
    adapter_key = "sura"
    supported_flows = {JobType.EPS_RADICACION}

    async def validate_preconditions(self, context: RpaContext) -> None:
        if not context.adjuntos:
            raise BusinessRuleError(
                code="MISSING_REQUIRED_ATTACHMENT",
                safe_detail="Faltan adjuntos requeridos para la EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

    async def run(self, context: RpaContext) -> RpaResult:
        return RpaResult(
            eps=self.eps_code,
            flow_type=_flow_type_value(context.flow_type),
            status="success",
            numero_radicado="RAD-SURA-001",
            screenshot_final=_build_success_evidence(context),
        )


class MockNuevaEpsAdapter:
    eps_code = "NUEVA_EPS"
    adapter_key = "nueva_eps"
    supported_flows = {JobType.EPS_RADICACION, JobType.SOLICITUD_TRANSCRIPCION}

    async def validate_preconditions(self, context: RpaContext) -> None:
        if not context.adjuntos:
            raise BusinessRuleError(
                code="MISSING_REQUIRED_ATTACHMENT",
                safe_detail="Faltan adjuntos requeridos para la EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

    async def run(self, context: RpaContext) -> RpaResult:
        return RpaResult(
            eps=self.eps_code,
            flow_type=_flow_type_value(context.flow_type),
            status="success",
            numero_radicado="RAD-NUEVA-001",
            screenshot_final=_build_success_evidence(context),
        )
