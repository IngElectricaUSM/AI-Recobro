import re
from datetime import date

from app.domain.models import ExtractedIncapacityFields

_CANONICAL_EPS_ALIASES: dict[str, str] = {
    "SANITAS": "SANITAS",
    "SURA": "SURA",
    "NUEVA": "NUEVA_EPS",
    "NUEVA EPS": "NUEVA_EPS",
    "SALUD TOTAL": "SALUD_TOTAL",
    "COMPENSAR": "COMPENSAR",
    "FAMISANAR": "FAMISANAR",
    "COOSALUD": "COOSALUD",
    "MUTUAL SER": "MUTUAL_SER",
}

_FIELD_PATTERNS: dict[str, re.Pattern[str]] = {
    "trabajador_nombre": re.compile(
        r"(?:Paciente|Nombre(?:\s+del\s+paciente)?)\s*:\s*(.+)",
        re.IGNORECASE,
    ),
    "trabajador_documento": re.compile(
        r"(?:CC|Documento|C\.?\s*C\.?|N[oº°]\.?\s*Documento)\s*:\s*([\d.\s]+)",
        re.IGNORECASE,
    ),
    "fecha_inicio": re.compile(
        r"Fecha\s+inicio\s*:\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})",
        re.IGNORECASE,
    ),
    "fecha_fin": re.compile(
        r"Fecha\s+fin\s*:\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})",
        re.IGNORECASE,
    ),
    "dias_incapacidad": re.compile(
        r"(?:D[ií]as(?:\s+de\s+incapacidad)?|D[ií]as)\s*:\s*(\d+)",
        re.IGNORECASE,
    ),
    "eps_detectada": re.compile(r"EPS\s*:\s*(.+)", re.IGNORECASE),
    "diagnostico": re.compile(r"Diagn[oó]stico\s*:\s*(.+)", re.IGNORECASE),
    "medico_nombre": re.compile(
        r"M[eé]dico(?:\s+tratante)?\s*:\s*(.+)",
        re.IGNORECASE,
    ),
    "registro_medico": re.compile(
        r"(?:Registro(?:\s+m[eé]dico)?|RM|R\.?\s*M\.?)\s*:\s*(\S+)",
        re.IGNORECASE,
    ),
    "ips_emisora": re.compile(r"IPS\s*:\s*(.+)", re.IGNORECASE),
    "tipo_incapacidad": re.compile(
        r"Tipo(?:\s+de\s+incapacidad)?\s*:\s*(.+)",
        re.IGNORECASE,
    ),
}


class FieldExtractionService:
    def extract_fields(self, raw_text: str) -> ExtractedIncapacityFields:
        trabajador_nombre = _extract_text_field(raw_text, "trabajador_nombre")
        trabajador_documento = _normalize_document(
            _extract_text_field(raw_text, "trabajador_documento")
        )
        fecha_inicio = _parse_date(_extract_text_field(raw_text, "fecha_inicio"))
        fecha_fin = _parse_date(_extract_text_field(raw_text, "fecha_fin"))
        dias_raw = _extract_text_field(raw_text, "dias_incapacidad")
        dias_incapacidad = int(dias_raw) if dias_raw is not None else None
        eps_raw = _extract_text_field(raw_text, "eps_detectada")
        eps_detectada = normalize_eps(eps_raw)
        diagnostico = _extract_text_field(raw_text, "diagnostico")
        medico_nombre = _extract_text_field(raw_text, "medico_nombre")
        registro_medico = _extract_text_field(raw_text, "registro_medico")
        ips_emisora = _extract_text_field(raw_text, "ips_emisora")
        tipo_incapacidad = _extract_text_field(raw_text, "tipo_incapacidad")

        extraction_warnings = _build_extraction_warnings(
            fecha_inicio=fecha_inicio,
            trabajador_documento=trabajador_documento,
            dias_incapacidad=dias_incapacidad,
            eps_detectada=eps_detectada,
        )

        return ExtractedIncapacityFields(
            trabajador_nombre=trabajador_nombre,
            trabajador_documento=trabajador_documento,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            dias_incapacidad=dias_incapacidad,
            eps_detectada=eps_detectada,
            diagnostico=diagnostico,
            medico_nombre=medico_nombre,
            registro_medico=registro_medico,
            ips_emisora=ips_emisora,
            tipo_incapacidad=tipo_incapacidad,
            extraction_warnings=extraction_warnings,
        )


def _extract_text_field(raw_text: str, field_name: str) -> str | None:
    pattern = _FIELD_PATTERNS[field_name]
    match = pattern.search(raw_text)
    if match is None:
        return None
    value = match.group(1).strip()
    return value or None


def _normalize_document(value: str | None) -> str | None:
    if value is None:
        return None
    digits = re.sub(r"\D", "", value)
    return digits or None


def _parse_date(value: str | None) -> date | None:
    if value is None:
        return None

    normalized = value.strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            from datetime import datetime

            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            continue

    slash_match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", normalized)
    if slash_match:
        day, month, year = slash_match.groups()
        return date(int(year), int(month), int(day))

    return None


def normalize_eps(value: str | None) -> str | None:
    if value is None:
        return None

    cleaned = value.upper().strip()
    cleaned = re.sub(r"E\.?\s*P\.?\s*S\.?", " ", cleaned)
    cleaned = re.sub(r"\bEPS\b", " ", cleaned)
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if cleaned in _CANONICAL_EPS_ALIASES:
        return _CANONICAL_EPS_ALIASES[cleaned]

    compact = cleaned.replace(" ", "_")
    if compact in _CANONICAL_EPS_ALIASES.values():
        return compact

    return compact or None


def _build_extraction_warnings(
    *,
    fecha_inicio: date | None,
    trabajador_documento: str | None,
    dias_incapacidad: int | None,
    eps_detectada: str | None,
) -> list[str]:
    warnings: list[str] = []
    if fecha_inicio is None:
        warnings.append("MISSING_START_DATE")
    if trabajador_documento is None:
        warnings.append("MISSING_WORKER_DOCUMENT")
    if dias_incapacidad is None:
        warnings.append("MISSING_DAYS")
    if eps_detectada is None:
        warnings.append("MISSING_EPS")
    return warnings
