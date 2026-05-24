import pytest

from app.adapters.rethus.factory import get_rethus_adapter
from app.adapters.rethus.mock import MockRethusAdapter
from app.core.config import Settings
from app.core.errors import RethusProviderError


def test_get_rethus_adapter_returns_mock_when_provider_is_mock():
    settings = Settings(rethus_provider="mock")
    adapter = get_rethus_adapter(settings)
    assert isinstance(adapter, MockRethusAdapter)


def test_get_rethus_adapter_returns_mock_when_provider_is_local_alias():
    settings = Settings(rethus_provider="local")
    adapter = get_rethus_adapter(settings)
    assert isinstance(adapter, MockRethusAdapter)


def test_get_rethus_adapter_raises_for_unsupported_provider():
    settings = Settings(rethus_provider="unknown")
    with pytest.raises(RethusProviderError) as error_info:
        get_rethus_adapter(settings)
    assert error_info.value.code == "RETHUS_PROVIDER_NOT_SUPPORTED"
