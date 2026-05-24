from app.adapters.verification.base import VerificationChallengeHandler
from app.adapters.verification.disabled import DisabledVerificationChallengeHandler
from app.core.config import Settings
from app.core.errors import VerificationChallengeConfigurationError


def get_verification_challenge_handler(
    settings: Settings,
) -> VerificationChallengeHandler:
    provider = settings.verification_challenge_provider.strip().lower() or "disabled"

    if not settings.verification_challenge_enabled or provider == "disabled":
        return DisabledVerificationChallengeHandler()

    msg = f"Proveedor de verificación no soportado: {provider}"
    raise VerificationChallengeConfigurationError(code="VERIFICATION_PROVIDER_NOT_SUPPORTED", safe_detail=msg)
