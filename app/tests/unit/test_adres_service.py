from datetime import date
from unittest.mock import AsyncMock

import pytest

from app.adapters.adres.mock import FailingAdresAdapter, MockAdresAdapter
from app.core.config import Settings
from app.schemas.callbacks import AdresResult
from app.services.adres_service import AdresService, ERROR_MESSAGE, SKIPPED_MESSAGE


@pytest.fixture
def settings() -> Settings:
    return Settings(adres_timeout_seconds=5)


@pytest.mark.asyncio
async def test_mock_adres_adapter_returns_success_result():
    adapter = MockAdresAdapter()
    result = await adapter.validate_eps("CC", "123456789", date(2026, 5, 1))

    assert result.status == "success"
    assert result.eps_encontrada == "SANITAS"


@pytest.mark.asyncio
async def test_adres_service_calls_adapter_with_required_fields(settings):
    adapter = AsyncMock(spec=MockAdresAdapter)
    adapter.validate_eps = AsyncMock(
        return_value=AdresResult(status="success", eps_encontrada="SANITAS")
    )
    service = AdresService(adapter, settings)

    result = await service.validate_eps(
        tipo_documento="CC",
        numero_documento="123456789",
        fecha_inicio=date(2026, 5, 1),
        eps_detectada="SANITAS",
    )

    adapter.validate_eps.assert_awaited_once_with("CC", "123456789", date(2026, 5, 1))
    assert result.status == "success"
    assert result.matches_document_eps is True


@pytest.mark.asyncio
async def test_adres_service_skips_when_start_date_missing(settings):
    service = AdresService(MockAdresAdapter(), settings)

    result = await service.validate_eps(
        tipo_documento="CC",
        numero_documento="123456789",
        fecha_inicio=None,
        eps_detectada="SANITAS",
    )

    assert result.status == "skipped"
    assert result.message == SKIPPED_MESSAGE


@pytest.mark.asyncio
async def test_adres_service_skips_when_worker_document_missing(settings):
    service = AdresService(MockAdresAdapter(), settings)

    result = await service.validate_eps(
        tipo_documento=None,
        numero_documento=None,
        fecha_inicio=date(2026, 5, 1),
        eps_detectada="SANITAS",
    )

    assert result.status == "skipped"
    assert result.message == SKIPPED_MESSAGE


@pytest.mark.asyncio
async def test_adres_service_returns_error_on_adapter_failure(settings):
    service = AdresService(FailingAdresAdapter(), settings)

    result = await service.validate_eps(
        tipo_documento="CC",
        numero_documento="123456789",
        fecha_inicio=date(2026, 5, 1),
        eps_detectada="SANITAS",
    )

    assert result.status == "error"
    assert result.message == ERROR_MESSAGE


@pytest.mark.asyncio
async def test_adres_service_marks_eps_mismatch(settings):
    service = AdresService(MockAdresAdapter(), settings)

    result = await service.validate_eps(
        tipo_documento="CC",
        numero_documento="123456999",
        fecha_inicio=date(2026, 5, 1),
        eps_detectada="SANITAS",
    )

    assert result.status == "success"
    assert result.eps_encontrada == "SURA"
    assert result.matches_document_eps is False


@pytest.mark.asyncio
async def test_adres_service_returns_error_when_adapter_reports_error(settings):
    service = AdresService(MockAdresAdapter(), settings)

    result = await service.validate_eps(
        tipo_documento="CC",
        numero_documento="000000001",
        fecha_inicio=date(2026, 5, 1),
        eps_detectada="SANITAS",
    )

    assert result.status == "error"
    assert result.message == ERROR_MESSAGE
