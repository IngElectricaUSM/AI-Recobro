from app.adapters.rethus.base import RethusAdapter
from app.adapters.rethus.mock import MockRethusAdapter
from app.core.config import Settings
from app.core.errors import RethusProviderError
from app.core.logging import get_logger

logger = get_logger("rethus_factory")

MOCK_PROVIDERS = {"mock", "local"}


def get_rethus_adapter(settings: Settings) -> RethusAdapter:
    provider = settings.rethus_provider.strip().lower()

    if provider in MOCK_PROVIDERS:
        return MockRethusAdapter()

    msg = f"Proveedor RETHUS no soportado: {provider}"
    raise RethusProviderError(code="RETHUS_PROVIDER_NOT_SUPPORTED", safe_detail=msg)
