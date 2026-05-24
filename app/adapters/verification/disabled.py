"""Handler por defecto: no resuelve desafíos y retorna error controlado."""

from __future__ import annotations

from app.adapters.verification.base import (
    VerificationChallengeContext,
    VerificationChallengeResult,
)
from app.core.errors import VerificationChallengeError
from app.core.logging import get_logger

logger = get_logger("verification_disabled_handler")

VERIFICATION_CHALLENGE_REQUIRED_DETAIL = (
    "La consulta requiere verificación autorizada y el solver no está habilitado"
)


class DisabledVerificationChallengeHandler:
    provider_name = "disabled"

    async def handle_challenge(
        self,
        context: VerificationChallengeContext,
    ) -> VerificationChallengeResult:
        logger.info(
            "verification_challenge_required",
            extra={
                "event": "verification_challenge_required",
                "component": "verification_disabled_handler",
                "safe_metadata": {
                    "provider": self.provider_name,
                    "source": context.source,
                    "challenge_type": context.challenge_type,
                    **context.safe_metadata,
                },
            },
        )
        raise VerificationChallengeError(
            code="VERIFICATION_CHALLENGE_REQUIRED",
            safe_detail=VERIFICATION_CHALLENGE_REQUIRED_DETAIL,
        )
