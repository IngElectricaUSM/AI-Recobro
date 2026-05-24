import json
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.adres.captcha_detection import (
    CaptchaPortalAssessment,
    assess_captcha_portal_state,
    iframe_url_indicates_captcha,
    sanitize_body_text_sample,
    text_indicates_captcha_required,
)
from app.adapters.adres.web import (
    AdresWebAdapter,
    build_captcha_required_error,
)
from app.core.config import Settings
from app.core.errors import AdresProviderError


def _build_adapter_with_page(page: MagicMock) -> AdresWebAdapter:
    async def portal_page_factory():
        return page, None

    return AdresWebAdapter(
        Settings(adres_provider="web"),
        portal_page_factory=portal_page_factory,
    )


def _configure_form_locators(
    mock_page: MagicMock,
    *,
    body_text: str,
    fields: list[dict[str, str | None]] | None = None,
    disabled_controls: int = 0,
) -> None:
    fields = fields or []

    body_locator = MagicMock()
    body_locator.inner_text = AsyncMock(return_value=body_text)

    form_locator = MagicMock()
    form_locator.count = AsyncMock(return_value=len(fields))

    def nth(index: int):
        field = fields[index]
        field_locator = MagicMock()
        field_locator.get_attribute = AsyncMock(side_effect=lambda attr: field.get(attr))
        return field_locator

    form_locator.nth = nth

    disabled_locator = MagicMock()
    disabled_locator.count = AsyncMock(return_value=disabled_controls)

    def locator_side_effect(selector: str):
        if selector == "body":
            return body_locator
        if selector == "input, select, textarea":
            return form_locator
        if selector.startswith("input"):
            return form_locator
        if "disabled" in selector:
            return disabled_locator
        fallback = MagicMock()
        fallback.count = AsyncMock(return_value=0)
        return fallback

    mock_page.locator = MagicMock(side_effect=locator_side_effect)
    mock_page.main_frame = mock_page.frames[0]
    for frame in mock_page.frames:
        frame.locator = MagicMock(side_effect=locator_side_effect)


def test_iframe_url_indicates_recaptcha():
    assert iframe_url_indicates_captcha(
        "https://www.google.com/recaptcha/enterprise/anchor?k=abc"
    )


def test_assess_captcha_detected_without_required_when_only_iframe_present():
    assessment = assess_captcha_portal_state(
        iframe_urls=["https://www.google.com/recaptcha/enterprise/anchor"],
        body_text_sample="Consulte su EPS Tipo de documento",
        form_fields=[{"name": "tipoDoc", "id": "tipoDoc", "placeholder": "Tipo documento"}],
    )

    assert assessment.captcha_detected is True
    assert assessment.captcha_required is False
    assert assessment.consultation_form_available is True


def test_assess_captcha_required_from_visible_message():
    assessment = assess_captcha_portal_state(
        iframe_urls=[],
        body_text_sample="Debe completar el captcha para continuar",
    )

    assert assessment.captcha_required is True
    assert "debe completar el captcha" in assessment.required_signals


def test_assess_captcha_required_from_human_validation_message():
    assessment = assess_captcha_portal_state(
        iframe_urls=[],
        body_text_sample="Verifique que no es un robot para continuar",
    )

    assert assessment.captcha_required is True


def test_sanitize_body_text_sample_redacts_document_like_numbers():
    sample = sanitize_body_text_sample("Documento 1234567890 consulta EPS")
    assert "1234567890" not in sample
    assert "[redacted]" in sample


@pytest.mark.asyncio
async def test_recaptcha_iframe_with_available_form_completes_consultation():
    from app.tests.unit.test_adres_web_adapter_consultation import (
        _build_adapter,
        _build_consultation_portal_page,
    )

    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        iframe_urls=["https://www.google.com/recaptcha/enterprise/anchor"],
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    assert result.eps_encontrada == "SANITAS"


@pytest.mark.asyncio
async def test_visible_captcha_required_message_raises_captcha_required():
    mock_page = MagicMock()
    mock_page.frames = [MagicMock(url="https://www.adres.gov.co/consulte-su-eps")]
    _configure_form_locators(
        mock_page,
        body_text="Debe completar el captcha para continuar",
    )

    adapter = _build_adapter_with_page(mock_page)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_CAPTCHA_REQUIRED"


@pytest.mark.asyncio
async def test_human_validation_block_raises_captcha_required():
    mock_page = MagicMock()
    mock_page.frames = [MagicMock(url="https://www.adres.gov.co/consulte-su-eps")]
    _configure_form_locators(
        mock_page,
        body_text="Verifique que no es un robot para continuar",
    )

    adapter = _build_adapter_with_page(mock_page)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_CAPTCHA_REQUIRED"


@pytest.mark.asyncio
async def test_no_consultation_form_available_returns_unavailable():
    mock_page = MagicMock()
    mock_page.frames = [MagicMock(url="https://www.adres.gov.co/consulte-su-eps")]
    mock_page.main_frame = mock_page.frames[0]
    mock_page.wait_for_timeout = AsyncMock()
    _configure_form_locators(mock_page, body_text="Página institucional sin formulario")
    mock_page.main_frame = mock_page.frames[0]
    for frame in mock_page.frames:
        frame.locator = mock_page.locator

    adapter = _build_adapter_with_page(mock_page)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_UNAVAILABLE"


@pytest.mark.asyncio
async def test_adres_web_adapter_does_not_log_document_or_html(caplog: pytest.LogCaptureFixture):
    mock_page = MagicMock()
    mock_page.frames = [
        MagicMock(url="https://www.adres.gov.co/consulte-su-eps"),
        MagicMock(url="https://www.google.com/recaptcha/enterprise/anchor"),
    ]
    sensitive_html = "<html><body>Documento 9876543210</body></html>"
    _configure_form_locators(
        mock_page,
        body_text=f"Consulte su EPS Tipo de documento {sensitive_html}",
        fields=[{"name": "tipoDoc", "id": "tipoDoc", "placeholder": None}],
    )

    adapter = _build_adapter_with_page(mock_page)

    with caplog.at_level("INFO"):
        with pytest.raises(AdresProviderError):
            await adapter.validate_eps("CC", "9876543210", date(2026, 5, 1))

    serialized_logs = json.dumps([record.message for record in caplog.records], ensure_ascii=False)
    assert "9876543210" not in serialized_logs
    assert "<html" not in serialized_logs.lower()


def test_build_captcha_required_error_is_controlled():
    error = build_captcha_required_error()
    assert error.code == "ADRES_CAPTCHA_REQUIRED"
    assert error.safe_detail


@pytest.mark.asyncio
async def test_submit_blocked_by_captcha_when_disabled_controls_and_message():
    mock_page = MagicMock()
    mock_page.frames = [MagicMock(url="https://www.adres.gov.co/consulte-su-eps")]
    _configure_form_locators(
        mock_page,
        body_text="Debe completar el captcha para continuar",
        disabled_controls=1,
    )

    adapter = _build_adapter_with_page(mock_page)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_CAPTCHA_REQUIRED"


def test_text_indicates_captcha_required_for_blocking_message():
    assert text_indicates_captcha_required("Complete el captcha para continuar")


def test_captcha_portal_assessment_dataclass_fields():
    assessment = CaptchaPortalAssessment(
        captcha_detected=True,
        captcha_required=False,
        consultation_form_available=True,
        detected_signals=("iframe_captcha",),
        required_signals=(),
    )
    assert assessment.captcha_detected is True
    assert assessment.captcha_required is False
