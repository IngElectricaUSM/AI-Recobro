import re
from collections.abc import Callable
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

_SPANISH_MONTHS: dict[str, int] = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_CIE10_CODE_PATTERN = re.compile(r"\b([A-TV-Z]\d{2,4})\b", re.IGNORECASE)

_NUMERIC_DATE_TOKEN = r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
_SPANISH_DATE_TOKEN = r"\d{1,2}[/-][A-Za-záéíóúñ]+[/-]\d{2,4}"
_DATE_TOKEN = rf"(?:{_NUMERIC_DATE_TOKEN}|{_SPANISH_DATE_TOKEN})"

_EPS_IPS_LINE_MARKERS = re.compile(
    r"\b(?:Centro\s+m[eé]dico|COOPSANA|CLINICA|COOPERATIVA)\b",
    re.IGNORECASE,
)

_LEGACY_FIELD_PATTERNS: dict[str, re.Pattern[str]] = {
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
        normalized_text = _normalize_raw_text(raw_text)

        trabajador_nombre = _extract_trabajador_nombre(normalized_text)
        trabajador_documento = _normalize_document(
            _extract_trabajador_documento(normalized_text)
        )
        fecha_inicio = _parse_date(_extract_fecha_inicio(normalized_text))
        fecha_fin = _parse_date(_extract_fecha_fin(normalized_text))
        dias_raw = _extract_dias_incapacidad(normalized_text)
        dias_incapacidad = int(dias_raw) if dias_raw is not None else None
        eps_detectada = normalize_eps(_extract_eps_detectada(normalized_text))
        diagnostico = _extract_diagnostico(normalized_text)
        medico_nombre = _extract_medico_nombre(normalized_text)
        registro_medico = _extract_registro_medico(normalized_text)
        ips_emisora = _extract_ips_emisora(normalized_text)
        tipo_incapacidad = normalize_tipo_incapacidad(
            _extract_tipo_incapacidad(normalized_text)
        )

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


def _normalize_raw_text(raw_text: str) -> str:
    return raw_text.replace("\r\n", "\n").replace("\r", "\n")


def _first_match(raw_text: str, patterns: list[re.Pattern[str]], group: int = 1) -> str | None:
    for pattern in patterns:
        match = pattern.search(raw_text)
        if match is None:
            continue
        value = match.group(group).strip()
        if value:
            return value
    return None


def _first_extractor(raw_text: str, extractors: list[Callable[[str], str | None]]) -> str | None:
    for extractor in extractors:
        value = extractor(raw_text)
        if value:
            return value.strip() or None
    return None


def _extract_trabajador_nombre(raw_text: str) -> str | None:
    return _first_extractor(
        raw_text,
        [
            _extract_nombre_colon,
            _extract_informacion_paciente,
            _extract_paciente_colon,
            _extract_worker_name_before_dias,
        ],
    )


def _extract_nombre_colon(raw_text: str) -> str | None:
    match = re.search(
        r"(?:^|\n)\s*Nombre\s*:\s*(.+)",
        raw_text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return _clean_person_name(match.group(1))


def _extract_informacion_paciente(raw_text: str) -> str | None:
    match = re.search(
        r"Informaci[oó]n\s+Paciente\s*:\s*(.+?)(?:\s+Tipo\s+Paciente\s*:|$)",
        raw_text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return _clean_person_name(match.group(1))


def _extract_paciente_colon(raw_text: str) -> str | None:
    match = re.search(
        r"(?:^|\n)\s*(?:Paciente|Nombre(?:\s+del\s+paciente)?)\s*:\s*(.+)",
        raw_text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return _clean_person_name(match.group(1))


def _extract_worker_name_before_dias(raw_text: str) -> str | None:
    final_block = re.search(
        r"D[ií]as\s*:?\s*\d+\s*Fecha\s+(?:de\s+)?Inicio",
        raw_text,
        re.IGNORECASE,
    )
    if final_block is not None:
        search_text = raw_text[: final_block.start()]
    else:
        boundaries = list(
            re.finditer(r"(?:\bD[ií]as\b|\bDURACI[oó]N\b)", raw_text, re.IGNORECASE)
        )
        search_text = raw_text[: boundaries[-1].start()] if boundaries else raw_text

    candidates: list[str] = []
    for line in search_text.splitlines():
        cleaned = line.strip()
        if not _looks_like_person_name(cleaned):
            continue
        candidates.append(_clean_person_name(cleaned))

    if not candidates:
        return None
    return candidates[-1]


def _extract_trabajador_documento(raw_text: str) -> str | None:
    return _first_extractor(
        raw_text,
        [
            _extract_identificacion_colon,
            _extract_numero_documento,
            _extract_legacy_documento,
            _extract_standalone_document_number,
        ],
    )


def _extract_identificacion_colon(raw_text: str) -> str | None:
    return _first_match(
        raw_text,
        [
            re.compile(
                r"Identificaci[oó]n\s*:\s*(?:C\.?\s*C\.?\s*)?([\d.\s]+)",
                re.IGNORECASE,
            ),
        ],
    )


def _extract_numero_documento(raw_text: str) -> str | None:
    return _first_match(
        raw_text,
        [
            re.compile(
                r"Tipo\s+Documento\s*:[^\n]*N[uú]mero\s*:\s*([\d.\s]+)",
                re.IGNORECASE,
            ),
            re.compile(r"N[uú]mero\s*:\s*([\d.\s]+)", re.IGNORECASE),
        ],
    )


def _extract_legacy_documento(raw_text: str) -> str | None:
    return _first_match(raw_text, [_LEGACY_FIELD_PATTERNS["trabajador_documento"]])


def _extract_standalone_document_number(raw_text: str) -> str | None:
    for line in raw_text.splitlines():
        cleaned = line.strip()
        if re.fullmatch(r"\d{8,12}", cleaned):
            return cleaned
    return None


def _extract_fecha_inicio(raw_text: str) -> str | None:
    combo = _extract_desde_hasta_combo(raw_text)
    if combo is not None:
        return combo[0]
    return _first_match(
        raw_text,
        [
            re.compile(rf"Desde\s*:\s*({_DATE_TOKEN})", re.IGNORECASE),
            re.compile(rf"Fecha\s+(?:de\s+)?Inicio\s*:\s*({_DATE_TOKEN})", re.IGNORECASE),
            re.compile(rf"Fecha\s+Inicial\s*:\s*({_DATE_TOKEN})", re.IGNORECASE),
            _LEGACY_FIELD_PATTERNS["fecha_inicio"],
        ],
    )


def _extract_fecha_fin(raw_text: str) -> str | None:
    combo = _extract_desde_hasta_combo(raw_text)
    if combo is not None:
        return combo[1]
    return _first_match(
        raw_text,
        [
            re.compile(rf"Hasta\s*:\s*({_DATE_TOKEN})", re.IGNORECASE),
            re.compile(rf"Fecha\s+Final\s*:\s*({_DATE_TOKEN})", re.IGNORECASE),
            _LEGACY_FIELD_PATTERNS["fecha_fin"],
        ],
    )


def _extract_desde_hasta_combo(raw_text: str) -> tuple[str, str] | None:
    match = re.search(
        rf"Desde\s*:\s*({_DATE_TOKEN})\s*[-–]?\s*Hasta\s*:\s*({_DATE_TOKEN})",
        raw_text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return match.group(1), match.group(2)


def _extract_dias_incapacidad(raw_text: str) -> str | None:
    return _first_match(
        raw_text,
        [
            re.compile(r"D[ií]as\s+de\s+[Ii]ncapacidad\s*:\s*(\d+)", re.IGNORECASE),
            re.compile(r"DURACI[oó]N\s+(\d+)\s+DIAS?", re.IGNORECASE),
            re.compile(r"D[ií]as\s*:\s*(\d+)", re.IGNORECASE),
            _LEGACY_FIELD_PATTERNS["dias_incapacidad"],
        ],
    )


def _extract_eps_detectada(raw_text: str) -> str | None:
    return _first_extractor(
        raw_text,
        [
            _extract_eps_entidad,
            _extract_eps_administradora,
            _extract_eps_standalone,
            _extract_eps_legacy,
        ],
    )


def _extract_eps_entidad(raw_text: str) -> str | None:
    return _first_match(
        raw_text,
        [re.compile(r"Entidad\s*:\s*(.+)", re.IGNORECASE)],
    )


def _extract_eps_administradora(raw_text: str) -> str | None:
    return _first_match(
        raw_text,
        [re.compile(r"Administradora\s+(.+)", re.IGNORECASE)],
    )


def _extract_eps_standalone(raw_text: str) -> str | None:
    for match in re.finditer(r"(?:^|\n)\s*(EPS\s+[^\n]+)", raw_text, re.IGNORECASE):
        candidate = match.group(1).strip()
        if _EPS_IPS_LINE_MARKERS.search(candidate):
            continue
        if normalize_eps(candidate) is None:
            continue
        return candidate
    return None


def _extract_eps_legacy(raw_text: str) -> str | None:
    return _first_match(raw_text, [_LEGACY_FIELD_PATTERNS["eps_detectada"]])


def _extract_diagnostico(raw_text: str) -> str | None:
    for pattern in (
        re.compile(
            r"Diagn[oó]stico\s+que\s+genera\s+la\s+incapacidad\s*:?\s*([A-TV-Z]\d{2,4})",
            re.IGNORECASE,
        ),
        re.compile(
            r"C[oó]digo\s+Diagn[oó]stico\s+Principal\s*:\s*([A-TV-Z]\d{2,4})",
            re.IGNORECASE,
        ),
        re.compile(r"Diagn[oó]stico\s+([A-TV-Z]\d{2,4})\b", re.IGNORECASE),
        _LEGACY_FIELD_PATTERNS["diagnostico"],
    ):
        match = pattern.search(raw_text)
        if match is None:
            continue
        if pattern is _LEGACY_FIELD_PATTERNS["diagnostico"]:
            code = _extract_cie10_code(match.group(1))
            return code or match.group(1).strip()
        return match.group(1).upper()
    return None


def _extract_medico_nombre(raw_text: str) -> str | None:
    return _first_extractor(
        raw_text,
        [
            _extract_medico_profesional,
            _extract_medico_sanitas,
            _extract_medico_with_document_prefix,
            _extract_medico_legacy,
        ],
    )


def _extract_medico_profesional(raw_text: str) -> str | None:
    match = re.search(
        r"Profesional\s+(.+?)\s+Registro\s+\d+",
        raw_text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return _clean_person_name(match.group(1))


def _extract_medico_sanitas(raw_text: str) -> str | None:
    match = re.search(
        r"((?:R\.\s*)?[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ\s\.]+?)\s+M[eé]dico\s+General",
        raw_text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return _clean_person_name(match.group(1))


def _extract_medico_with_document_prefix(raw_text: str) -> str | None:
    match = re.search(
        r"M[eé]dico\s*:\s*\d+\s+(.+?)(?:\n|$)",
        raw_text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return _clean_person_name(match.group(1))


def _extract_medico_legacy(raw_text: str) -> str | None:
    value = _first_match(raw_text, [_LEGACY_FIELD_PATTERNS["medico_nombre"]])
    if value is None:
        return None
    return _clean_person_name(re.sub(r"^\d+\s+", "", value))


def _extract_registro_medico(raw_text: str) -> str | None:
    return _first_extractor(
        raw_text,
        [
            _extract_registro_sanitas,
            _extract_registro_profesional,
            _extract_registro_t_profesional,
            _extract_registro_medico_line,
            _extract_registro_legacy,
        ],
    )


def _extract_registro_sanitas(raw_text: str) -> str | None:
    return _first_match(
        raw_text,
        [
            re.compile(
                r"RM\.?\s*Registro\s+m[eé]dico\s+(\d+)",
                re.IGNORECASE,
            ),
        ],
    )


def _extract_registro_profesional(raw_text: str) -> str | None:
    return _first_match(
        raw_text,
        [re.compile(r"Profesional\s+.+?\s+Registro\s+(\d+)", re.IGNORECASE)],
    )


def _extract_registro_t_profesional(raw_text: str) -> str | None:
    return _first_match(
        raw_text,
        [re.compile(r"T\.\s*Profesional\s+(\d+)", re.IGNORECASE)],
    )


def _extract_registro_medico_line(raw_text: str) -> str | None:
    match = re.search(r"M[eé]dico\s*:\s*(\d+)", raw_text, re.IGNORECASE)
    if match is None:
        return None
    return match.group(1)


def _extract_registro_legacy(raw_text: str) -> str | None:
    value = _first_match(raw_text, [_LEGACY_FIELD_PATTERNS["registro_medico"]])
    if value is None:
        return None
    if re.search(r"[A-Za-z]", value):
        return value.strip()
    digits = re.sub(r"\D", "", value)
    return digits or value


def _extract_ips_emisora(raw_text: str) -> str | None:
    return _first_extractor(
        raw_text,
        [
            _extract_ips_legacy,
            _extract_ips_sanitas_centro,
            _extract_ips_clinica,
            _extract_ips_cooperativa,
        ],
    )


def _extract_ips_legacy(raw_text: str) -> str | None:
    return _first_match(raw_text, [_LEGACY_FIELD_PATTERNS["ips_emisora"]])


def _extract_ips_sanitas_centro(raw_text: str) -> str | None:
    match = re.search(
        r"(?:^|\n)\s*(EPS\s+Sanitas\s+Centro\s+m[eé]dico\s+.+)$",
        raw_text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    return match.group(1).strip()


def _extract_ips_clinica(raw_text: str) -> str | None:
    match = re.search(r"^(CLINICA\s+.+)$", raw_text, re.IGNORECASE | re.MULTILINE)
    if match is None:
        return None
    return match.group(1).strip()


def _extract_ips_cooperativa(raw_text: str) -> str | None:
    match = re.search(r"^(.+\bIPS)\s*$", raw_text, re.IGNORECASE | re.MULTILINE)
    if match is None:
        return None
    return match.group(1).strip()


def _extract_tipo_incapacidad(raw_text: str) -> str | None:
    return _first_extractor(
        raw_text,
        [
            _extract_tipo_enfermedad_general,
            _extract_tipo_origen_comun,
            _extract_tipo_legacy,
        ],
    )


def _extract_tipo_enfermedad_general(raw_text: str) -> str | None:
    if re.search(r"Enfermedad\s+General\s*\(\s*EG\s*\)", raw_text, re.IGNORECASE):
        return "Enfermedad General (EG)"
    if re.search(r"Enfermedad\s+General", raw_text, re.IGNORECASE):
        return "Enfermedad General"
    return None


def _extract_tipo_origen_comun(raw_text: str) -> str | None:
    if re.search(r"Origen\s*:\s*Comun", raw_text, re.IGNORECASE):
        return "Origen: Comun"
    return None


def _extract_tipo_legacy(raw_text: str) -> str | None:
    return _first_match(raw_text, [_LEGACY_FIELD_PATTERNS["tipo_incapacidad"]])


def _clean_person_name(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value.strip())
    cleaned = re.sub(r"\s+(?:Tipo\s+Paciente|Sexo|Contributivo).*$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def _looks_like_person_name(value: str) -> bool:
    if not value or len(value) < 8:
        return False
    if re.search(r"\d", value):
        return False
    if re.search(
        r"\b(EPS|IPS|DIAGN|ADMINISTRADORA|PROFESIONAL|COOPERATIVA|CLINICA|DURACION|MEDICINA)\b",
        value,
        re.IGNORECASE,
    ):
        return False
    words = value.split()
    return len(words) >= 2 and all(word.replace(".", "").isalpha() for word in words[:4])


def _extract_cie10_code(value: str) -> str | None:
    match = _CIE10_CODE_PATTERN.search(value)
    if match is None:
        return None
    return match.group(1).upper()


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

    spanish_match = re.fullmatch(
        r"(\d{1,2})[/-]([A-Za-záéíóúñ]+)[/-](\d{2,4})",
        normalized,
        re.IGNORECASE,
    )
    if spanish_match:
        day_raw, month_raw, year_raw = spanish_match.groups()
        month = _SPANISH_MONTHS.get(month_raw.lower())
        if month is not None:
            year = int(year_raw)
            if year < 100:
                year += 2000
            return date(year, month, int(day_raw))

    slash_match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", normalized)
    if slash_match:
        day, month, year = slash_match.groups()
        return date(int(year), int(month), int(day))

    return None


def normalize_eps(value: str | None) -> str | None:
    if value is None:
        return None

    upper_value = value.upper()
    if "SURAMERICANA" in upper_value or re.search(r"\bSURA\b", upper_value):
        return "SURA"
    if "SALUD TOTAL" in upper_value:
        return "SALUD_TOTAL"
    if "SANITAS" in upper_value:
        return "SANITAS"

    cleaned = upper_value.strip()
    cleaned = re.sub(r"E\.?\s*P\.?\s*S\.?", " ", cleaned)
    cleaned = re.sub(r"\bEPS\d*\b", " ", cleaned)
    cleaned = re.sub(r"\bEPS\b", " ", cleaned)
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if cleaned in _CANONICAL_EPS_ALIASES:
        return _CANONICAL_EPS_ALIASES[cleaned]

    compact = cleaned.replace(" ", "_")
    if compact in _CANONICAL_EPS_ALIASES.values():
        return compact

    return compact or None


def normalize_tipo_incapacidad(value: str | None) -> str | None:
    if value is None:
        return None

    if re.search(r"enfermedad\s+general|\(\s*eg\s*\)", value, re.IGNORECASE):
        return "ENFERMEDAD_GENERAL"
    if re.search(r"origen\s*:\s*comun", value, re.IGNORECASE):
        return "ENFERMEDAD_GENERAL"

    normalized = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    normalized = re.sub(r"\s+", " ", normalized).strip().upper().replace(" ", "_")
    return normalized or None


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
