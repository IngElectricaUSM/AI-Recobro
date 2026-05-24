from datetime import date

from app.schemas.callbacks import AdresResult

MOCK_EPS_ENCONTRADA = "SANITAS"
MOCK_EPS_MISMATCH = "SURA"
MOCK_ERROR_DOCUMENT = "000000001"


class MockAdresAdapter:
    async def validate_eps(
        self,
        tipo_documento: str,
        numero_documento: str,
        fecha_inicio: date,
    ) -> AdresResult:
        if numero_documento == MOCK_ERROR_DOCUMENT:
            return AdresResult(
                status="error",
                message="ADRES validation failed",
            )

        eps_encontrada = MOCK_EPS_MISMATCH if numero_documento.endswith("999") else MOCK_EPS_ENCONTRADA
        return AdresResult(
            status="success",
            eps_encontrada=eps_encontrada,
        )


class FailingAdresAdapter:
    async def validate_eps(
        self,
        tipo_documento: str,
        numero_documento: str,
        fecha_inicio: date,
    ) -> AdresResult:
        raise RuntimeError("ADRES provider unavailable")
