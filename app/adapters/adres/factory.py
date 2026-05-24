from app.adapters.adres.base import AdresAdapter
from app.adapters.adres.mock import MockAdresAdapter
from app.adapters.verification.factory import get_verification_challenge_handler
from app.core.config import Settings
from app.core.errors import AdresProviderError
from app.core.logging import get_logger

logger = get_logger("adres_factory")

MOCK_PROVIDERS = {"mock", "local"}


def get_adres_adapter(settings: Settings) -> AdresAdapter:
    provider = settings.adres_provider.strip().lower()

    if provider in MOCK_PROVIDERS:
        return MockAdresAdapter()

    if provider == "web":
        try:
            from app.adapters.adres.web import AdresWebAdapter

            return AdresWebAdapter(
                settings,
                verification_challenge_handler=get_verification_challenge_handler(settings),
            )
        except AdresProviderError as error:
            if settings.adres_fallback_to_mock:
                logger.warning(
                    "adres_provider_fallback_to_mock",
                    extra={
                        "event": "adres_provider_fallback_to_mock",
                        "component": "adres_factory",
                        "safe_metadata": {
                            "requested_provider": provider,
                            "reason": error.code,
                        },
                    },
                )
                return MockAdresAdapter()
            raise

    msg = f"Proveedor ADRES no soportado: {provider}"
    raise AdresProviderError(code="ADRES_PROVIDER_NOT_SUPPORTED", safe_detail=msg)
