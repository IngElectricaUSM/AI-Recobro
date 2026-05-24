"""Interacción con el formulario y parseo de resultados del portal ADRES."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from app.services.field_extraction_service import normalize_eps

CONSULTATION_FRAME_HINTS = (
    "consultarafiliado",
    "aplicaciones.adres.gov.co",
    "bdua_internet",
)

TIPO_DOCUMENTO_SELECTORS = (
    "select[id*='tipo' i]",
    "select[name*='tipo' i]",
    "select[id*='tipodoc' i]",
    "select[name*='tipodoc' i]",
)
NUMERO_FIELD_SELECTOR_STRATEGIES = (
    ("label_adjacent_input", "label:has-text('Número') + input, label:has-text('Número') ~ input"),
    ("input_id_num", "input[id*='num' i]"),
    ("input_name_num", "input[name*='num' i]"),
    ("input_id_documento", "input[id*='documento' i]:not([id*='tipo' i])"),
    ("input_name_documento", "input[name*='documento' i]:not([name*='tipo' i])"),
    ("input_type_text", "input[type='text']"),
)
NUMERO_LABEL_PATTERN = re.compile(r"^N[uú]mero", re.IGNORECASE)
SECOND_VISIBLE_TEXT_INPUT_SELECTOR = (
    "input[type='text']:visible, input:not([type]):visible, input[type='text'], input:not([type])"
)
DEFAULT_FIELD_TIMEOUT_MS = 3_000
TIPO_SELECTION_SETTLE_MS = 300
FECHA_INICIO_SELECTORS = (
    "input[id*='fecha' i]",
    "input[name*='fecha' i]",
    "input[type='date']",
)
CONSULTAR_BUTTON_PATTERN = re.compile(r"consultar", re.IGNORECASE)
CONSULTAR_BUTTON_SELECTORS = (
    "button:has-text('Consultar')",
    "input[type='submit'][value*='Consultar' i]",
    "input[type='button'][value*='Consultar' i]",
    "input[value*='Consultar' i]",
    "button[type='submit']",
    "input[type='submit']",
    "a:has-text('Consultar')",
    "[id*='consultar' i]",
    "[name*='consultar' i]",
)
VISIBLE_FORM_SELECTOR = "form:visible"
SUBMIT_PROGRESS_SETTLE_MS = 2_000
CAPTCHA_PROGRESS_HINTS = (
    "captcha",
    "no es un robot",
    "verificación humana",
    "verifique que no es un robot",
)

EPS_RESULT_PATTERNS = (
    re.compile(
        r"(?:Entidad(?:\s+de\s+salud)?|Nombre\s+(?:de\s+la\s+)?EPS)\s*[:\-]\s*([^\n\r]{3,120})",
        re.IGNORECASE,
    ),
    re.compile(
        r"EPS\s*[:\-]\s*([^\n\r]{3,120})",
        re.IGNORECASE,
    ),
)
ESTADO_AFILIACION_PATTERNS = (
    re.compile(
        r"Estado(?:\s+de\s+afiliaci[oó]n)?\s*[:\-]?\s*"
        r"(ACTIVO|INACTIVO|VIGENTE|RETIRADO|SUSPENDIDO|NO\s+AFILIADO)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"Afiliaci[oó]n\s*[:\-]?\s*(ACTIVO|INACTIVO|VIGENTE|RETIRADO|SUSPENDIDO|NO\s+AFILIADO)\b",
        re.IGNORECASE,
    ),
)
REGIMEN_LABEL_PATTERN = re.compile(
    r"R[eé]gimen\s*[:\-]\s*([^\n\r]{2,80})",
    re.IGNORECASE,
)
FECHA_CONSULTA_PATTERNS = (
    re.compile(
        r"Fecha(?:\s+de\s+(?:consulta|actualizaci[oó]n|afiliaci[oó]n(?:\s+efectiva)?))?\s*[:\-]?\s*"
        r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})",
        re.IGNORECASE,
    ),
)
SIN_AFILIACION_PATTERNS = (
    re.compile(r"no\s+se\s+encuentra\s+afiliado", re.IGNORECASE),
    re.compile(r"sin\s+afiliaci[oó]n", re.IGNORECASE),
    re.compile(r"no\s+registra\s+afiliaci[oó]n", re.IGNORECASE),
    re.compile(r"no\s+existe\s+informaci[oó]n", re.IGNORECASE),
)

_CANONICAL_EPS_VALUES = frozenset(
    {
        "SANITAS",
        "SURA",
        "NUEVA_EPS",
        "SALUD_TOTAL",
        "COMPENSAR",
        "FAMISANAR",
        "COOSALUD",
        "MUTUAL_SER",
    }
)
_VALID_REGIMEN_VALUES = frozenset(
    {
        "CONTRIBUTIVO",
        "SUBSIDIADO",
        "ESPECIAL",
        "EXCEPCION",
        "NO APLICA",
    }
)
_VALID_ESTADO_VALUES = frozenset(
    {
        "ACTIVO",
        "INACTIVO",
        "VIGENTE",
        "RETIRADO",
        "SUSPENDIDO",
        "NO AFILIADO",
    }
)
_INSTITUTIONAL_EPS_MARKERS = (
    "DE LOS RECURSOS",
    "SISTEMA GENERAL",
    "ADMINISTRADORA DE LOS RECURSOS",
    "ADMINISTRADORA DE LOS RECURSOS DEL SISTEMA",
    "SEGURIDAD SOCIAL EN SALUD",
    "ADRES",
    "MINISTERIO",
    "GOBIERNO",
    "BDUA",
    "SUPERINTENDENCIA",
)
_HEADER_MARKERS = frozenset(
    {
        "EPS",
        "ENTIDAD",
        "ENTIDAD DE SALUD",
        "ENTIDAD EPS",
        "REGIMEN",
        "ESTADO",
        "ESTADO DE AFILIACION",
        "FECHA",
        "FECHA DE AFILIACION",
        "FECHA DE AFILIACION EFECTIVA",
        "FECHA DE CONSULTA",
        "FECHA DE ACTUALIZACION",
        "NOMBRE",
        "TIPO",
        "TIPO DOCUMENTO",
        "NUMERO",
        "NUMERO DOCUMENTO",
        "RESULTADO",
        "CONSULTA",
    }
)
_KNOWN_EPS_TOKENS = (
    "SANITAS",
    "SURA",
    "NUEVA",
    "SALUD TOTAL",
    "SALUD_TOTAL",
    "COMPENSAR",
    "FAMISANAR",
    "COOSALUD",
    "MUTUAL SER",
    "MUTUAL_SER",
    "EMSSANAR",
    "CAPITAL SALUD",
    "SOS",
    "COOMEVA",
    "ALIANSALUD",
    "MEDIMAS",
    "AMBUQ",
)


@dataclass(frozen=True)
class ParsedAdresConsultation:
    eps_encontrada: str | None = None
    estado_afiliacion: str | None = None
    regimen: str | None = None
    fecha_consulta: date | None = None
    sin_afiliacion: bool = False
    parse_metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class ConsultationCaptureError(Exception):
    code: str
    safe_metadata: dict[str, Any] | None = None

    def __str__(self) -> str:
        return self.code


@dataclass(frozen=True)
class SubmitProgress:
    kind: str
    strategy_name: str
    popup_page: Any | None = None


@dataclass(frozen=True)
class FormFillError(Exception):
    code: str
    safe_metadata: dict[str, Any]

    def __str__(self) -> str:
        return self.code


@dataclass(frozen=True)
class NumeroFillOutcome:
    success: bool
    strategy_name: str | None = None
    field_visible: bool = False
    value_written: bool = False
    write_method: str | None = None

    def to_safe_metadata(self, numero_documento: str) -> dict[str, Any]:
        return {
            **build_safe_document_metadata(numero_documento),
            "strategy_name": self.strategy_name,
            "field_visible": self.field_visible,
            "value_written": self.value_written,
            "write_method": self.write_method,
        }


DEFAULT_POPUP_WAIT_TIMEOUT_MS = 5_000
DEFAULT_PAGE_SETTLE_TIMEOUT_MS = 2_000


def find_consultation_frame(page: Any) -> Any:
    for frame in page.frames:
        frame_url = (getattr(frame, "url", "") or "").lower()
        if any(hint in frame_url for hint in CONSULTATION_FRAME_HINTS):
            return frame
    return page.main_frame


def redact_document_numbers_in_text(text: str) -> str:
    return re.sub(r"\d{6,}", "[redacted]", text)


def build_safe_document_metadata(numero_documento: str) -> dict[str, Any]:
    digits = re.sub(r"\D", "", numero_documento)
    suffix_masked = None
    if len(digits) >= 2:
        suffix_masked = f"**{digits[-2:]}"
    return {
        "document_length": len(digits),
        "document_suffix_masked": suffix_masked,
    }


def parse_consultation_result(body_text: str) -> ParsedAdresConsultation:
    normalized_text = redact_document_numbers_in_text(body_text)
    sin_afiliacion = any(pattern.search(normalized_text) for pattern in SIN_AFILIACION_PATTERNS)
    lines = _visible_lines(normalized_text)
    headers_detected: list[str] = []
    table_detected = False

    table_fields = _parse_from_table(lines, headers_detected)
    table_detected = bool(headers_detected)

    label_fields = _parse_from_label_value(normalized_text)
    merged_fields = _merge_parsed_fields(table_fields, label_fields)

    eps_encontrada = _sanitize_eps_candidate(merged_fields.get("eps"))
    estado_afiliacion = _sanitize_estado_candidate(merged_fields.get("estado"))
    regimen = _sanitize_regimen_candidate(merged_fields.get("regimen"))
    fecha_raw = merged_fields.get("fecha")
    if fecha_raw is not None and _is_column_header(fecha_raw):
        fecha_raw = None
    fecha_consulta = _parse_fecha_consulta(fecha_raw)

    if sin_afiliacion and estado_afiliacion is None:
        estado_afiliacion = "NO AFILIADO"

    parse_metadata = {
        "visible_line_count": len(lines),
        "table_detected": table_detected,
        "headers_detected": headers_detected,
    }

    return ParsedAdresConsultation(
        eps_encontrada=eps_encontrada,
        estado_afiliacion=estado_afiliacion,
        regimen=regimen,
        fecha_consulta=fecha_consulta,
        sin_afiliacion=sin_afiliacion,
        parse_metadata=parse_metadata,
    )


def consultation_result_is_interpretable(parsed: ParsedAdresConsultation) -> bool:
    if parsed.sin_afiliacion:
        return True
    if parsed.eps_encontrada is not None and _is_valid_normalized_eps(parsed.eps_encontrada):
        return True
    if parsed.estado_afiliacion in _VALID_ESTADO_VALUES:
        return True
    return False


def _visible_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _normalize_label(value: str) -> str:
    cleaned = value.strip().upper()
    cleaned = (
        cleaned.replace("Á", "A")
        .replace("É", "E")
        .replace("Í", "I")
        .replace("Ó", "O")
        .replace("Ú", "U")
        .replace("Ñ", "N")
    )
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip(" .:\t\r\n-")


def _is_column_header(value: str) -> bool:
    normalized = _normalize_label(value)
    if normalized in _HEADER_MARKERS:
        return True
    for marker in (
        "FECHA DE AFILIACION",
        "FECHA DE CONSULTA",
        "ESTADO DE AFILIACION",
        "ENTIDAD DE SALUD",
    ):
        if marker in normalized and not re.search(r"\d", normalized):
            return True
    return False


def _contains_institutional_marker(value: str) -> bool:
    normalized = _normalize_label(value)
    return any(marker in normalized for marker in _INSTITUTIONAL_EPS_MARKERS)


def _sanitize_eps_candidate(raw_value: str | None) -> str | None:
    if raw_value is None:
        return None
    candidate = raw_value.strip()
    if not candidate or _is_column_header(candidate) or _contains_institutional_marker(candidate):
        return None

    normalized = normalize_eps(candidate)
    if normalized is None or not _is_valid_normalized_eps(normalized):
        return None
    return normalized


def _is_valid_normalized_eps(normalized: str) -> bool:
    if normalized in _CANONICAL_EPS_VALUES:
        return True
    if _contains_institutional_marker(normalized.replace("_", " ")):
        return False

    compact_upper = normalized.replace("_", " ").upper()
    if any(token.replace("_", " ") in compact_upper for token in _KNOWN_EPS_TOKENS):
        return True
    if normalized.endswith("_EPS") or compact_upper.startswith("EPS "):
        return True
    if re.search(r"\bEPS\b", compact_upper):
        return True
    return False


def _sanitize_regimen_candidate(raw_value: str | None) -> str | None:
    if raw_value is None:
        return None
    candidate = raw_value.strip()
    if not candidate or _is_column_header(candidate):
        return None

    normalized = _normalize_label(candidate)
    for regimen_value in _VALID_REGIMEN_VALUES:
        if re.search(rf"\b{regimen_value}\b", normalized):
            return regimen_value
    return None


def _sanitize_estado_candidate(raw_value: str | None) -> str | None:
    if raw_value is None:
        return None
    candidate = re.sub(r"\s+", " ", raw_value.strip()).upper()
    if _is_column_header(candidate):
        return None
    for estado_value in _VALID_ESTADO_VALUES:
        estado_pattern = estado_value.replace(" ", r"\s+")
        if re.search(rf"\b{estado_pattern}\b", candidate):
            return estado_value
    return None


def _split_table_row(line: str) -> list[str]:
    if "\t" in line:
        return [cell.strip() for cell in line.split("\t") if cell.strip()]
    return [cell.strip() for cell in re.split(r"\s{2,}", line) if cell.strip()]


def _looks_like_header_row(cells: list[str]) -> bool:
    if len(cells) < 2:
        return False
    header_hits = sum(1 for cell in cells if _is_column_header(cell) or _header_to_field_key(cell) is not None)
    return header_hits >= 2


def _header_to_field_key(header: str) -> str | None:
    normalized = _normalize_label(header)
    if "ENTIDAD" in normalized or normalized == "EPS" or normalized.endswith(" EPS"):
        return "eps"
    if "REGIMEN" in normalized:
        return "regimen"
    if "ESTADO" in normalized:
        return "estado"
    if "FECHA" in normalized:
        return "fecha"
    return None


def _parse_from_table(
    lines: list[str],
    headers_detected: list[str],
) -> dict[str, str] | None:
    for index, line in enumerate(lines):
        cells = _split_table_row(line)
        if not _looks_like_header_row(cells):
            continue

        headers_detected.extend(_normalize_label(cell) for cell in cells)
        if index + 1 >= len(lines):
            return None

        data_cells = _split_table_row(lines[index + 1])
        if not data_cells or all(_is_column_header(cell) for cell in data_cells):
            return None

        mapped: dict[str, str] = {}
        for header, value in zip(cells, data_cells, strict=False):
            field_key = _header_to_field_key(header)
            if field_key is None or not value.strip():
                continue
            mapped[field_key] = value.strip()
        return mapped or None
    return None


def _parse_from_label_value(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}

    eps_raw = _extract_first_match(text, EPS_RESULT_PATTERNS)
    if eps_raw is not None:
        fields["eps"] = eps_raw.strip()

    estado_raw = _extract_first_match(text, ESTADO_AFILIACION_PATTERNS)
    if estado_raw is not None:
        fields["estado"] = estado_raw.strip()

    regimen_match = REGIMEN_LABEL_PATTERN.search(text)
    if regimen_match is not None:
        fields["regimen"] = regimen_match.group(1).strip()

    fecha_raw = _extract_first_match(text, FECHA_CONSULTA_PATTERNS)
    if fecha_raw is not None:
        fields["fecha"] = fecha_raw.strip()

    return fields


def _merge_parsed_fields(
    table_fields: dict[str, str] | None,
    label_fields: dict[str, str],
) -> dict[str, str | None]:
    merged: dict[str, str | None] = {
        "eps": None,
        "estado": None,
        "regimen": None,
        "fecha": None,
    }
    for source in (table_fields or {}, label_fields):
        for key, value in source.items():
            if value and merged.get(key) is None:
                merged[key] = value
    return merged


def _extract_first_match(text: str, patterns: tuple[re.Pattern[str], ...]) -> str | None:
    for pattern in patterns:
        match = pattern.search(text)
        if match is None:
            continue
        value = match.group(1).strip(" .:\n\r\t")
        if value:
            return value
    return None


def _parse_fecha_consulta(value: str | None) -> date | None:
    if value is None:
        return None
    cleaned = value.strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


async def read_visible_text(page: Any, frame: Any) -> str:
    chunks: list[str] = []
    seen: set[str] = set()
    for target in (frame, page):
        chunks.extend(await _read_body_text_chunks(target, seen))
    combined = "\n".join(chunks)
    return redact_document_numbers_in_text(combined)


async def read_visible_text_from_popup(popup_page: Any) -> str:
    chunks: list[str] = []
    seen: set[str] = set()
    chunks.extend(await _read_body_text_chunks(popup_page, seen))
    combined = "\n".join(chunks)
    return redact_document_numbers_in_text(combined)


async def _read_body_text_chunks(target: Any, seen: set[str]) -> list[str]:
    chunks: list[str] = []
    try:
        text = await target.locator("body").inner_text(timeout=5_000)
    except Exception:
        return chunks
    normalized = text.strip()
    if normalized and normalized not in seen:
        seen.add(normalized)
        chunks.append(normalized)
    return chunks


async def submit_and_capture_consultation_result(
    page: Any,
    frame: Any,
    *,
    popup_wait_timeout_ms: int = DEFAULT_POPUP_WAIT_TIMEOUT_MS,
    popup_load_timeout_ms: int | None = None,
    page_settle_timeout_ms: int = DEFAULT_PAGE_SETTLE_TIMEOUT_MS,
) -> ParsedAdresConsultation:
    """Envía la consulta con estrategias robustas y lee el resultado."""
    resolved_popup_load_timeout_ms = popup_load_timeout_ms or max(
        popup_wait_timeout_ms,
        10_000,
    )
    baseline = await _capture_submit_baseline(page, frame)
    strategies = (
        ("consultar_button_click", _build_consultar_button_action),
        ("numero_enter_key", _build_numero_enter_action),
        ("visible_form_submit", _build_visible_form_submit_action),
    )
    attempted_strategies: list[str] = []

    for strategy_name, action_builder in strategies:
        action = await action_builder(frame)
        if action is None:
            continue
        attempted_strategies.append(strategy_name)
        progress = await _attempt_submit_strategy(
            page,
            frame,
            baseline=baseline,
            strategy_name=strategy_name,
            action=action,
            popup_wait_timeout_ms=popup_wait_timeout_ms,
            popup_load_timeout_ms=resolved_popup_load_timeout_ms,
            page_settle_timeout_ms=page_settle_timeout_ms,
        )
        if progress is None:
            continue
        if progress.kind == "popup":
            return await _parse_popup_consultation_result(progress.popup_page)
        return await _parse_page_result(page, frame)

    raise ConsultationCaptureError(
        code="ADRES_FORM_SUBMIT_FAILED",
        safe_metadata={"attempted_strategies": attempted_strategies},
    )


async def _parse_popup_consultation_result(popup_page: Any) -> ParsedAdresConsultation:
    try:
        visible_text = await read_visible_text_from_popup(popup_page)
        parsed = parse_consultation_result(visible_text)
        if not consultation_result_is_interpretable(parsed):
            raise ConsultationCaptureError(code="ADRES_UNSUPPORTED_RESULT_FORMAT")
        return parsed
    finally:
        await _close_popup_safely(popup_page)


async def _attempt_submit_strategy(
    page: Any,
    frame: Any,
    *,
    baseline: dict[str, str],
    strategy_name: str,
    action: Any,
    popup_wait_timeout_ms: int,
    popup_load_timeout_ms: int,
    page_settle_timeout_ms: int,
) -> SubmitProgress | None:
    action_error: Exception | None = None
    action_completed = False
    try:
        async with page.expect_popup(timeout=popup_wait_timeout_ms) as popup_info:
            try:
                await action()
                action_completed = True
            except Exception as error:
                action_error = error
                raise
        popup_page = await popup_info.value
        try:
            await popup_page.wait_for_load_state(
                "domcontentloaded",
                timeout=popup_load_timeout_ms,
            )
        except Exception as error:
            if _is_playwright_timeout_error(error):
                raise ConsultationCaptureError(code="ADRES_PORTAL_TIMEOUT") from error
            raise ConsultationCaptureError(code="ADRES_PORTAL_TIMEOUT") from error
        return SubmitProgress(kind="popup", strategy_name=strategy_name, popup_page=popup_page)
    except ConsultationCaptureError:
        raise
    except Exception as error:
        if action_error is not None:
            raise action_error
        if not _is_playwright_timeout_error(error) or not action_completed:
            return None
        await page.wait_for_timeout(page_settle_timeout_ms)
        progress_kind = await _detect_submit_progress(page, frame, baseline)
        if progress_kind is None:
            return None
        return SubmitProgress(kind=progress_kind, strategy_name=strategy_name)


async def _capture_submit_baseline(page: Any, frame: Any) -> dict[str, str]:
    frame_url = getattr(frame, "url", "") or ""
    body_text = await read_visible_text(page, frame)
    return {
        "frame_url": frame_url if isinstance(frame_url, str) else "",
        "body_text": body_text,
    }


async def _detect_submit_progress(page: Any, frame: Any, baseline: dict[str, str]) -> str | None:
    frame_url = getattr(frame, "url", "") or ""
    if isinstance(frame_url, str) and frame_url and frame_url != baseline["frame_url"]:
        return "navigation"

    current_text = await read_visible_text(page, frame)
    if current_text == baseline["body_text"]:
        return None

    if _text_indicates_captcha(current_text):
        return "captcha"

    parsed = parse_consultation_result(current_text)
    if consultation_result_is_interpretable(parsed):
        return "result"

    return "content_changed"


def _text_indicates_captcha(text: str) -> bool:
    normalized = text.lower()
    return any(hint in normalized for hint in CAPTCHA_PROGRESS_HINTS)


async def _build_consultar_button_action(frame: Any):
    button, _selector_name = await _find_actionable_consultar_button(frame)
    if button is None:
        return None

    async def action() -> None:
        await button.click(timeout=DEFAULT_FIELD_TIMEOUT_MS)

    return action


async def _find_actionable_consultar_button(frame: Any) -> tuple[Any | None, str | None]:
    for selector in CONSULTAR_BUTTON_SELECTORS:
        locator = frame.locator(selector)
        try:
            count = await locator.count()
        except TypeError:
            count = locator.count()
        if count == 0:
            continue
        button = locator.first
        if await _is_control_actionable(button):
            return button, selector

    role_locator = frame.get_by_role("button", name=CONSULTAR_BUTTON_PATTERN)
    if await _locator_has_visible_target(role_locator):
        button = role_locator.first
        if await _is_control_actionable(button):
            return button, "get_by_role_button_consultar"

    return None, None


async def _is_control_actionable(control: Any) -> bool:
    try:
        await control.wait_for(state="visible", timeout=DEFAULT_FIELD_TIMEOUT_MS)
    except Exception:
        return False
    try:
        disabled = await control.is_disabled()
    except TypeError:
        disabled = control.is_disabled()
    except Exception:
        disabled = False
    return not disabled


async def _build_numero_enter_action(frame: Any):
    async for _strategy_name, field in _iter_numero_field_locators(frame):
        async def action(field=field) -> None:
            await field.press("Enter")

        return action
    return None


async def _build_visible_form_submit_action(frame: Any):
    form_locator = frame.locator(VISIBLE_FORM_SELECTOR)
    try:
        count = await form_locator.count()
    except TypeError:
        count = form_locator.count()
    if count == 0:
        return None

    form = form_locator.first
    try:
        await form.wait_for(state="visible", timeout=DEFAULT_FIELD_TIMEOUT_MS)
    except Exception:
        return None

    async def action() -> None:
        await form.evaluate("form => form.submit()")

    return action


async def submit_consultation_form(frame: Any) -> None:
    """Compatibilidad: ejecuta click en Consultar si está disponible."""
    action = await _build_consultar_button_action(frame)
    if action is None:
        return
    await action()


async def _close_popup_safely(popup_page: Any) -> None:
    try:
        await popup_page.close()
    except Exception:
        pass


async def _parse_page_result(page: Any, frame: Any) -> ParsedAdresConsultation:
    visible_text = await read_visible_text(page, frame)
    parsed = parse_consultation_result(visible_text)
    if not consultation_result_is_interpretable(parsed):
        raise ConsultationCaptureError(code="ADRES_UNSUPPORTED_RESULT_FORMAT")
    return parsed


async def fill_consultation_form(
    frame: Any,
    *,
    tipo_documento: str,
    numero_documento: str,
    fecha_inicio: date,
) -> bool:
    tipo_filled = await _fill_tipo_documento(frame, tipo_documento)
    if not tipo_filled:
        return False

    await _wait_after_tipo_selection(frame)

    numero_outcome = await _fill_numero_documento(frame, numero_documento)
    if not numero_outcome.success:
        numero_outcome = await _fill_numero_documento(frame, numero_documento)

    if not numero_outcome.success:
        raise FormFillError(
            code="ADRES_FORM_FILL_FAILED",
            safe_metadata=numero_outcome.to_safe_metadata(numero_documento),
        )

    await _fill_fecha_inicio(frame, fecha_inicio)
    return True


def _is_playwright_timeout_error(error: Exception) -> bool:
    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    except ImportError:
        return isinstance(error, TimeoutError)
    return isinstance(error, (TimeoutError, PlaywrightTimeoutError))


async def _fill_tipo_documento(frame: Any, tipo_documento: str) -> bool:
    for selector in TIPO_DOCUMENTO_SELECTORS:
        locator = frame.locator(selector)
        try:
            count = await locator.count()
        except TypeError:
            count = locator.count()
        if count == 0:
            continue
        select = locator.first
        try:
            await select.select_option(label=re.compile(tipo_documento, re.IGNORECASE))
            return True
        except Exception:
            pass
        try:
            await select.select_option(value=tipo_documento)
            return True
        except Exception:
            continue
    return False


async def _wait_after_tipo_selection(frame: Any) -> None:
    try:
        await frame.wait_for_timeout(TIPO_SELECTION_SETTLE_MS)
    except AttributeError:
        pass
    except Exception:
        pass


async def _fill_numero_documento(frame: Any, numero_documento: str) -> NumeroFillOutcome:
    last_outcome = NumeroFillOutcome(success=False)

    async for strategy_name, field in _iter_numero_field_locators(frame):
        outcome = await _try_fill_numero_field(
            field,
            numero_documento,
            strategy_name=strategy_name,
        )
        if outcome.success:
            return outcome
        last_outcome = outcome

    return last_outcome


async def _iter_numero_field_locators(frame: Any):
    label_locator = frame.get_by_label(NUMERO_LABEL_PATTERN)
    if await _locator_has_visible_target(label_locator):
        yield "label_get_by_label", label_locator.first

    for strategy_name, selector in NUMERO_FIELD_SELECTOR_STRATEGIES:
        locator = frame.locator(selector)
        if await _locator_has_visible_target(locator):
            yield strategy_name, locator.first

    visible_inputs = frame.locator(SECOND_VISIBLE_TEXT_INPUT_SELECTOR)
    try:
        count = await visible_inputs.count()
    except TypeError:
        count = visible_inputs.count()
    if count >= 2:
        yield "second_visible_text_input", visible_inputs.nth(1)


async def _locator_has_visible_target(locator: Any) -> bool:
    try:
        count = await locator.count()
    except TypeError:
        count = locator.count()
    if count == 0:
        return False
    try:
        await locator.first.wait_for(state="visible", timeout=2_000)
        return True
    except Exception:
        return count > 0


async def _try_fill_numero_field(
    field: Any,
    numero_documento: str,
    *,
    strategy_name: str,
) -> NumeroFillOutcome:
    field_visible = False
    try:
        await field.wait_for(state="visible", timeout=DEFAULT_FIELD_TIMEOUT_MS)
        field_visible = True
    except Exception:
        return NumeroFillOutcome(
            success=False,
            strategy_name=strategy_name,
            field_visible=False,
        )

    for write_method in ("fill", "type"):
        try:
            await field.click(timeout=DEFAULT_FIELD_TIMEOUT_MS)
            await field.fill("", timeout=DEFAULT_FIELD_TIMEOUT_MS)
            if write_method == "fill":
                await field.fill(numero_documento, timeout=DEFAULT_FIELD_TIMEOUT_MS)
            else:
                await field.type(numero_documento, delay=30, timeout=10_000)
            if await _input_value_matches(field, numero_documento):
                return NumeroFillOutcome(
                    success=True,
                    strategy_name=strategy_name,
                    field_visible=field_visible,
                    value_written=True,
                    write_method=write_method,
                )
        except Exception:
            continue

    return NumeroFillOutcome(
        success=False,
        strategy_name=strategy_name,
        field_visible=field_visible,
        value_written=False,
    )


async def _input_value_matches(field: Any, expected_value: str) -> bool:
    try:
        current_value = await field.input_value()
    except TypeError:
        current_value = field.input_value()
    except Exception:
        return False
    return current_value == expected_value


async def _fill_fecha_inicio(frame: Any, fecha_inicio: date) -> bool:
    formatted = fecha_inicio.isoformat()
    for selector in FECHA_INICIO_SELECTORS:
        locator = frame.locator(selector)
        try:
            count = await locator.count()
        except TypeError:
            count = locator.count()
        if count == 0:
            continue
        field = locator.first
        try:
            await field.fill(formatted, timeout=3_000)
            return True
        except Exception:
            continue
    return False
