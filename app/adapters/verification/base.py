"""Contratos para resolver desafíos de verificación en fuentes oficiales."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

VerificationChallengeSource = Literal["adres", "rethus"]


@dataclass(frozen=True)
class VerificationChallengeContext:
    source: VerificationChallengeSource
    challenge_type: str
    page: Any | None = None
    safe_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class VerificationChallengeResult:
    status: str
    safe_detail: str | None = None


class VerificationChallengeHandler(Protocol):
    provider_name: str

    async def handle_challenge(
        self,
        context: VerificationChallengeContext,
    ) -> VerificationChallengeResult:
        ...
