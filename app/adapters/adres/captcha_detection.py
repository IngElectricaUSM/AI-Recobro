"""Detección segura de captcha/validación humana en portal ADRES."""

from __future__ import annotations

import re
from dataclasses import dataclass

CAPTCHA_WIDGET_MARKERS = (
    "recaptcha",
    "hcaptcha",
    "g-recaptcha",
    "cf-turnstile",
)
CAPTCHA_REQUIRED_TEXT_MARKERS = (
    "validacion humana requerida",
    "validación humana requerida",
    "verifique que no es un robot",
    "verificar que usted es un humano",
    "debe completar el captcha",
    "debe completar la verificacion",
    "debe completar la verificación",
    "complete el captcha",
    "complete la verificacion",
    "complete la verificación",
    "captcha es obligatorio",
    "resuelva el captcha",
    "resuelva la verificacion",
    "resuelva la verificación",
    "i am not a robot",
    "no soy un robot",
)
CONSULTATION_FORM_TEXT_MARKERS = (
    "tipo de documento",
    "tipo documento",
    "numero de documento",
    "número de documento",
    "identificacion",
    "identificación",
    "consultar afiliado",
    "consulte su eps",
)
CONSULTATION_FIELD_HINTS = (
    "tipodoc",
    "tipo_doc",
    "tipodocumento",
    "tipo documento",
    "numdoc",
    "num_doc",
    "numerodocumento",
    "numero documento",
    "documento",
    "identificacion",
    "identificación",
    "consultar",
)


@dataclass(frozen=True)
class CaptchaPortalAssessment:
    captcha_detected: bool
    captcha_required: bool
    consultation_form_available: bool
    detected_signals: tuple[str, ...] = ()
    required_signals: tuple[str, ...] = ()


def iframe_url_indicates_captcha(frame_url: str) -> bool:
    lowered = frame_url.lower()
    return any(marker in lowered for marker in CAPTCHA_WIDGET_MARKERS + ("captcha",))


def find_captcha_required_markers(text: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    if not normalized:
        return []
    return [marker for marker in CAPTCHA_REQUIRED_TEXT_MARKERS if marker in normalized]


def text_indicates_captcha_required(text: str) -> bool:
    return bool(find_captcha_required_markers(text))


def consultation_form_available_from_text(text: str) -> bool:
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    if not normalized:
        return False
    return any(marker in normalized for marker in CONSULTATION_FORM_TEXT_MARKERS)


def consultation_form_available_from_fields(
    form_fields: list[dict[str, str | None]],
) -> bool:
    for field in form_fields:
        combined = " ".join(
            value
            for value in (
                field.get("name"),
                field.get("id"),
                field.get("placeholder"),
            )
            if value
        ).lower()
        if any(hint in combined for hint in CONSULTATION_FIELD_HINTS):
            return True
    return False


def assess_captcha_portal_state(
    *,
    iframe_urls: list[str],
    body_text_sample: str,
    form_fields: list[dict[str, str | None]] | None = None,
    submit_blocked_by_captcha: bool = False,
) -> CaptchaPortalAssessment:
    detected_signals: list[str] = []
    if any(iframe_url_indicates_captcha(url) for url in iframe_urls):
        detected_signals.append("iframe_captcha")

    required_signals = find_captcha_required_markers(body_text_sample)
    if submit_blocked_by_captcha:
        required_signals.append("submit_blocked_by_captcha")

    form_fields = form_fields or []
    form_available = consultation_form_available_from_text(
        body_text_sample
    ) or consultation_form_available_from_fields(form_fields)

    return CaptchaPortalAssessment(
        captcha_detected=bool(detected_signals),
        captcha_required=bool(required_signals),
        consultation_form_available=form_available,
        detected_signals=tuple(detected_signals),
        required_signals=tuple(required_signals),
    )


def sanitize_body_text_sample(body_text: str, *, max_length: int = 500) -> str:
    normalized = re.sub(r"\s+", " ", body_text).strip()
    normalized = re.sub(r"\d{6,}", "[redacted]", normalized)
    return normalized[:max_length]
