from datetime import date
from typing import Protocol

from app.schemas.callbacks import AdresResult


class AdresAdapter(Protocol):
    async def validate_eps(
        self,
        tipo_documento: str,
        numero_documento: str,
        fecha_inicio: date,
    ) -> AdresResult:
        ...
