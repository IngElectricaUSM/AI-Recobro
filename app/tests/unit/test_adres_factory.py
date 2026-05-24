from datetime import date

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.adres.factory import get_adres_adapter
from app.adapters.adres.mock import MockAdresAdapter
from app.adapters.adres.web import AdresWebAdapter, DEFAULT_ADRES_SOURCE_URL
from app.core.config import Settings
from app.core.errors import AdresProviderError


def test_get_adres_adapter_returns_mock_when_provider_is_mock():
    settings = Settings(adres_provider="mock")
    adapter = get_adres_adapter(settings)
    assert isinstance(adapter, MockAdresAdapter)


def test_get_adres_adapter_returns_mock_when_provider_is_local_alias():
    settings = Settings(adres_provider="local")
    adapter = get_adres_adapter(settings)
    assert isinstance(adapter, MockAdresAdapter)


def test_get_adres_adapter_returns_web_when_provider_is_web():
    settings = Settings(adres_provider="web")
    adapter = get_adres_adapter(settings)
    assert isinstance(adapter, AdresWebAdapter)
    assert adapter.source_url == DEFAULT_ADRES_SOURCE_URL


def test_get_adres_adapter_web_uses_configured_source_url():
    settings = Settings(
        adres_provider="web",
        adres_source_url="https://www.adres.gov.co/consulte-su-eps",
    )
    adapter = get_adres_adapter(settings)
    assert isinstance(adapter, AdresWebAdapter)
    assert adapter.source_url == "https://www.adres.gov.co/consulte-su-eps"


def test_get_adres_adapter_raises_for_unsupported_provider():
    settings = Settings(adres_provider="unknown")
    with pytest.raises(AdresProviderError) as error_info:
        get_adres_adapter(settings)
    assert error_info.value.code == "ADRES_PROVIDER_NOT_SUPPORTED"


@pytest.mark.asyncio
async def test_adres_web_adapter_raises_unavailable_when_no_captcha_detected():
    from app.adapters.adres.web import AdresWebAdapter

    settings = Settings(adres_provider="web")

    mock_page = MagicMock()
    mock_main = MagicMock(url="https://www.adres.gov.co/consulte-su-eps")
    mock_page.frames = [mock_main]
    mock_page.main_frame = mock_main
    mock_page.wait_for_timeout = AsyncMock()

    body_locator = MagicMock()
    body_locator.inner_text = AsyncMock(return_value="Consulte su EPS")
    form_locator = MagicMock()
    form_locator.count = AsyncMock(return_value=0)
    disabled_locator = MagicMock()
    disabled_locator.count = AsyncMock(return_value=0)

    def locator_side_effect(selector: str):
        if selector == "body":
            return body_locator
        if selector == "input, select, textarea":
            return form_locator
        if "disabled" in selector:
            return disabled_locator
        return form_locator

    mock_main.locator = MagicMock(side_effect=locator_side_effect)
    mock_page.locator = MagicMock(side_effect=locator_side_effect)

    async def portal_page_factory():
        return mock_page, None

    adapter = AdresWebAdapter(settings, portal_page_factory=portal_page_factory)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "123456789", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_UNAVAILABLE"
    assert "formulario" in error_info.value.safe_detail.lower()
