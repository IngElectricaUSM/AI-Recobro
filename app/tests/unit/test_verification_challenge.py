import json
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.adres.web import AdresWebAdapter, resolve_verification_challenge
from app.adapters.rethus.web import RethusWebAdapter
from app.adapters.verification.base import VerificationChallengeContext
from app.adapters.verification.disabled import DisabledVerificationChallengeHandler
from app.adapters.verification.factory import get_verification_challenge_handler
from app.core.config import Settings
from app.core.errors import AdresProviderError, RethusProviderError, VerificationChallengeError


@pytest.mark.asyncio
async def test_disabled_handler_returns_verification_challenge_required():
    handler = DisabledVerificationChallengeHandler()
    context = VerificationChallengeContext(
        source="adres",
        challenge_type="captcha",
        safe_metadata={"source_host": "www.adres.gov.co"},
    )

    with pytest.raises(VerificationChallengeError) as error_info:
        await handler.handle_challenge(context)

    assert error_info.value.code == "VERIFICATION_CHALLENGE_REQUIRED"


def test_factory_returns_disabled_handler_by_default():
    settings = Settings()
    handler = get_verification_challenge_handler(settings)

    assert handler.provider_name == "disabled"


def test_factory_returns_disabled_when_enabled_but_provider_disabled():
    settings = Settings(
        verification_challenge_enabled=True,
        verification_challenge_provider="disabled",
    )
    handler = get_verification_challenge_handler(settings)

    assert handler.provider_name == "disabled"


def test_factory_raises_for_unsupported_provider_when_enabled():
    settings = Settings(
        verification_challenge_enabled=True,
        verification_challenge_provider="unknown_solver",
    )

    with pytest.raises(Exception) as error_info:
        get_verification_challenge_handler(settings)

    assert "unknown_solver" in str(error_info.value)


@pytest.mark.asyncio
async def test_adres_web_adapter_accepts_injected_disabled_handler():
    mock_page = MagicMock()
    mock_main_frame = MagicMock()
    mock_main_frame.url = "https://www.adres.gov.co/consulte-su-eps"
    mock_consultation_frame = MagicMock()
    mock_consultation_frame.url = (
        "https://aplicaciones.adres.gov.co/BDUA_Internet/Pages/ConsultarAfiliadoWeb_2.aspx"
    )
    mock_page.frames = [mock_main_frame, mock_consultation_frame]
    mock_page.main_frame = mock_main_frame
    mock_page.wait_for_timeout = AsyncMock()

    body_locator = MagicMock()
    body_locator.inner_text = AsyncMock(
        return_value="Debe completar el captcha para continuar\nTipo de documento"
    )
    form_locator = MagicMock()
    form_locator.count = AsyncMock(return_value=1)
    form_locator.nth = MagicMock(
        return_value=MagicMock(
            get_attribute=AsyncMock(
                side_effect=lambda attr: {"name": "tipoDoc", "id": "tipoDoc"}.get(attr)
            )
        )
    )
    disabled_locator = MagicMock()
    disabled_locator.count = AsyncMock(return_value=1)

    def locator_side_effect(selector: str):
        if selector == "body":
            return body_locator
        if selector.startswith("input, select"):
            return form_locator
        if "disabled" in selector:
            return disabled_locator
        fallback = MagicMock()
        fallback.count = AsyncMock(return_value=0)
        return fallback

    mock_consultation_frame.locator = MagicMock(side_effect=locator_side_effect)
    mock_page.locator = MagicMock(side_effect=locator_side_effect)

    async def portal_page_factory():
        return mock_page, None

    adapter = AdresWebAdapter(
        Settings(adres_provider="web"),
        portal_page_factory=portal_page_factory,
        verification_challenge_handler=DisabledVerificationChallengeHandler(),
    )

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "VERIFICATION_CHALLENGE_REQUIRED"


@pytest.mark.asyncio
async def test_rethus_web_adapter_accepts_injected_disabled_handler():
    mock_page = MagicMock()
    mock_page.frames = [MagicMock(url="https://rethus.example.gov.co")]
    mock_page.main_frame = mock_page.frames[0]
    mock_page.wait_for_timeout = AsyncMock()

    body_locator = MagicMock()
    body_locator.inner_text = AsyncMock(
        return_value="Debe completar el captcha para continuar\nConsulta médico rethus"
    )
    form_locator = MagicMock()
    form_locator.count = AsyncMock(return_value=1)
    field_locator = MagicMock()
    field_locator.get_attribute = AsyncMock(side_effect=lambda attr: {"name": "registro"}.get(attr))
    form_locator.nth = MagicMock(return_value=field_locator)
    disabled_locator = MagicMock()
    disabled_locator.count = AsyncMock(return_value=1)

    def locator_side_effect(selector: str):
        if selector == "body":
            return body_locator
        if selector.startswith("input, select"):
            return form_locator
        if selector.startswith("input"):
            return form_locator
        if "disabled" in selector:
            return disabled_locator
        fallback = MagicMock()
        fallback.count = AsyncMock(return_value=0)
        return fallback

    mock_page.locator = MagicMock(side_effect=locator_side_effect)
    for frame in mock_page.frames:
        frame.locator = MagicMock(side_effect=locator_side_effect)

    async def portal_page_factory():
        return mock_page, None

    adapter = RethusWebAdapter(
        Settings(rethus_provider="web"),
        source_url="https://rethus.example.gov.co",
        portal_page_factory=portal_page_factory,
        verification_challenge_handler=DisabledVerificationChallengeHandler(),
    )

    with pytest.raises(RethusProviderError) as error_info:
        await adapter.validate_doctor("Dr. Test", "RM-123")

    assert error_info.value.code == "VERIFICATION_CHALLENGE_REQUIRED"


@pytest.mark.asyncio
async def test_disabled_handler_does_not_log_sensitive_data(caplog: pytest.LogCaptureFixture):
    handler = DisabledVerificationChallengeHandler()
    sensitive_page = MagicMock()
    sensitive_page.content = AsyncMock(return_value="<html>9876543210 imagen captcha</html>")

    context = VerificationChallengeContext(
        source="adres",
        challenge_type="captcha",
        page=sensitive_page,
        safe_metadata={
            "source_host": "www.adres.gov.co",
            "tipo_documento": "CC",
        },
    )

    with caplog.at_level("INFO"):
        with pytest.raises(VerificationChallengeError):
            await handler.handle_challenge(context)

    serialized_logs = json.dumps(
        [record.message for record in caplog.records]
        + [getattr(record, "safe_metadata", None) for record in caplog.records],
        ensure_ascii=False,
        default=str,
    )
    assert "9876543210" not in serialized_logs
    assert "<html" not in serialized_logs.lower()
    assert "imagen captcha" not in serialized_logs.lower()


@pytest.mark.asyncio
async def test_resolve_verification_challenge_maps_error_to_adres_provider_error():
    mock_page = MagicMock()
    assessment = MagicMock(
        captcha_detected=True,
        captcha_required=False,
        detected_signals=("iframe_captcha",),
        required_signals=(),
    )

    with pytest.raises(AdresProviderError) as error_info:
        await resolve_verification_challenge(
            DisabledVerificationChallengeHandler(),
            page=mock_page,
            assessment=assessment,
            source="adres",
            source_url="https://www.adres.gov.co/consulte-su-eps",
            tipo_documento="CC",
        )

    assert error_info.value.code == "VERIFICATION_CHALLENGE_REQUIRED"
