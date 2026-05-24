from typing import Protocol

from app.schemas.callbacks import RethusResult


class RethusAdapter(Protocol):
    async def validate_doctor(
        self,
        medico_nombre: str | None,
        registro_medico: str | None,
    ) -> RethusResult:
        ...
