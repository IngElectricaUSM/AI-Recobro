from app.adapters.adres.base import AdresAdapter
from app.adapters.adres.mock import MockAdresAdapter
from app.core.config import Settings
from app.core.errors import AdresProviderError
from app.core.logging import get_logger

logger = get_logger("adres_factory")

MOCK_PROVIDERS = {"mock", "local"}


def get_adres_adapter(settings: Settings) -> AdresAdapter:
    provider = settings.adres_provider.strip().lower()

    if provider in MOCK_PROVIDERS:
        return MockAdresAdapter()

    msg = f"Proveedor ADRES no soportado: {provider}"
    raise AdresProviderError(code="ADRES_PROVIDER_NOT_SUPPORTED", safe_detail=msg)
