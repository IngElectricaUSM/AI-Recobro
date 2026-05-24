from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.enums import (
    EvidenceType,
    JobEvent,
    JobStatus,
    RecommendationActionType,
    RiskOverallStatus,
    Severity,
)
from app.domain.models import ExtractedIncapacityFields


class OcrFields(BaseModel):
    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    dias_incapacidad: int | None = None
    eps_detectada: str | None = None
    diagnostico: str | None = None
    medico_nombre: str | None = None
    registro_medico: str | None = None


class OcrResult(BaseModel):
    status: Literal["processed", "error"]
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    fields: OcrFields = Field(default_factory=OcrFields)


class AdresResult(BaseModel):
    status: Literal["success", "error", "skipped", "not_executed"]
    eps_encontrada: str | None = None
    estado_afiliacion: str | None = None
    regimen: str | None = None
    vigencia_hasta: date | None = None
    matches_document_eps: bool | None = None
    message: str | None = None


class RethusResult(BaseModel):
    status: Literal["success", "error", "skipped", "not_executed"]
    rethus: str | None = None
    medico_nombre: str | None = None
    registro_medico: str | None = None
    message: str | None = None


class Recommendation(BaseModel):
    code: str
    message: str
    action_type: RecommendationActionType
    user_action_required: bool


class RiskAlert(BaseModel):
    code: str
    severity: Severity
    message: str
    source: str
    blocking: bool
    recommendation: Recommendation | None = None


class RiskAssessment(BaseModel):
    overall_status: RiskOverallStatus
    alerts: list[RiskAlert]


class EvidenceRef(BaseModel):
    type: EvidenceType
    storage_key: str
    mime_type: str
    checksum: str | None = None
    captured_at: datetime


class ErrorPayload(BaseModel):
    code: str
    severity: Severity
    source: str
    retryable: bool
    user_action_required: bool
    safe_detail: str


class RadicacionResult(BaseModel):
    flow_type: Literal["eps_radicacion", "solicitud_transcripcion"]
    eps: str
    numero_radicado: str | None = None
    estado_sugerido: str | None = None


class ProcessingResult(BaseModel):
    ocr: OcrResult
    adres: AdresResult | None = None
    rethus: RethusResult | None = None
    risk: RiskAssessment
    evidences: list[EvidenceRef] = Field(default_factory=list)


class RpaResult(BaseModel):
    eps: str
    flow_type: Literal["eps_radicacion", "solicitud_transcripcion"]
    status: Literal["success", "error"]
    numero_radicado: str | None = None
    comprobante_ref: EvidenceRef | None = None
    screenshot_final: EvidenceRef | None = None
    error: ErrorPayload | None = None


class CallbackResult(BaseModel):
    ocr: OcrResult | None = None
    extracted_fields: ExtractedIncapacityFields | None = None
    adres: AdresResult | None = None
    rethus: RethusResult | None = None
    risk: RiskAssessment | None = None
    radicacion: RadicacionResult | None = None


class CallbackPayload(BaseModel):
    job_uuid: str = Field(min_length=1)
    incapacidad_uuid: str = Field(min_length=1)
    event: JobEvent
    status: JobStatus
    progress: int = Field(ge=0, le=100)
    message: str
    timestamp: datetime
    result_partial: dict[str, Any] | None = None
    result: CallbackResult | None = None
    error: ErrorPayload | None = None
    evidences: list[EvidenceRef] = Field(default_factory=list)
