import pytest

from app.adapters.adres.factory import get_adres_adapter
from app.adapters.adres.mock import MockAdresAdapter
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


def test_get_adres_adapter_raises_for_unsupported_provider():
    settings = Settings(adres_provider="unknown")
    with pytest.raises(AdresProviderError) as error_info:
        get_adres_adapter(settings)
    assert error_info.value.code == "ADRES_PROVIDER_NOT_SUPPORTED"
