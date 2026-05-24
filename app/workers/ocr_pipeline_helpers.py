from typing import Any

from app.core.config import Settings
from app.domain.models import ExtractedIncapacityFields, EpsRules, OcrTextResult
from app.domain.rules import get_eps_max_file_size_kb
from app.schemas.callbacks import OcrFields, OcrResult


def build_eps_rules(extracted_fields: ExtractedIncapacityFields) -> EpsRules:
    eps_code = extracted_fields.eps_detectada or "SANITAS"
    return EpsRules(
        eps_code=eps_code,
        max_file_size_kb=get_eps_max_file_size_kb(eps_code),
        active=True,
    )


def is_ocr_text_usable(ocr_text: OcrTextResult) -> bool:
    return bool(ocr_text.raw_text.strip())


def build_ocr_result(
    extracted_fields: ExtractedIncapacityFields,
    confidence: float | None,
) -> OcrResult:
    return OcrResult(
        status="processed",
        confidence=confidence,
        fields=OcrFields(
            fecha_inicio=extracted_fields.fecha_inicio,
            fecha_fin=extracted_fields.fecha_fin,
            dias_incapacidad=extracted_fields.dias_incapacidad,
            eps_detectada=extracted_fields.eps_detectada,
            diagnostico=extracted_fields.diagnostico,
            medico_nombre=extracted_fields.medico_nombre,
            registro_medico=extracted_fields.registro_medico,
        ),
    )


def should_include_raw_text_in_callbacks(settings: Settings) -> bool:
    return settings.allow_raw_text_in_callbacks


def append_raw_text_if_allowed(
    payload: dict[str, Any],
    *,
    raw_text: str,
    settings: Settings,
) -> dict[str, Any]:
    if should_include_raw_text_in_callbacks(settings):
        payload["raw_text"] = raw_text
    return payload
