from app.schemas.callbacks import RethusResult

MOCK_ERROR_REGISTRO = "RM000001"
MOCK_NOT_FOUND_REGISTRO = "RM99999"


class MockRethusAdapter:
    async def validate_doctor(
        self,
        medico_nombre: str | None,
        registro_medico: str | None,
    ) -> RethusResult:
        if registro_medico == MOCK_ERROR_REGISTRO:
            return RethusResult(
                status="error",
                message="RETHUS validation failed",
            )

        if registro_medico == MOCK_NOT_FOUND_REGISTRO:
            return RethusResult(
                status="success",
                rethus="NO_ENCONTRADO",
                medico_nombre=medico_nombre,
                registro_medico=registro_medico,
            )

        return RethusResult(
            status="success",
            rethus="VALIDADO",
            medico_nombre=medico_nombre,
            registro_medico=registro_medico,
        )


class FailingRethusAdapter:
    async def validate_doctor(
        self,
        medico_nombre: str | None,
        registro_medico: str | None,
    ) -> RethusResult:
        raise RuntimeError("RETHUS provider unavailable")
