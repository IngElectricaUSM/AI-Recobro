from unittest.mock import AsyncMock

import pytest

from app.adapters.rethus.mock import FailingRethusAdapter, MockRethusAdapter
from app.core.config import Settings
from app.schemas.callbacks import RethusResult
from app.services.rethus_service import ERROR_MESSAGE, RethusService, SKIPPED_MESSAGE


@pytest.fixture
def settings() -> Settings:
    return Settings(rethus_timeout_seconds=5)


@pytest.mark.asyncio
async def test_mock_rethus_adapter_returns_validated_result():
    adapter = MockRethusAdapter()
    result = await adapter.validate_doctor("ANA RODRIGUEZ", "RM12345")

    assert result.status == "success"
    assert result.rethus == "VALIDADO"
    assert result.medico_nombre == "ANA RODRIGUEZ"
    assert result.registro_medico == "RM12345"


@pytest.mark.asyncio
async def test_rethus_service_calls_adapter_with_doctor_fields(settings):
    adapter = AsyncMock(spec=MockRethusAdapter)
    adapter.validate_doctor = AsyncMock(
        return_value=RethusResult(
            status="success",
            rethus="VALIDADO",
            medico_nombre="ANA RODRIGUEZ",
            registro_medico="RM12345",
        )
    )
    service = RethusService(adapter, settings)

    result = await service.validate_doctor(
        medico_nombre="ANA RODRIGUEZ",
        registro_medico="RM12345",
    )

    adapter.validate_doctor.assert_awaited_once_with("ANA RODRIGUEZ", "RM12345")
    assert result.status == "success"
    assert result.rethus == "VALIDADO"


@pytest.mark.asyncio
async def test_rethus_service_skips_when_doctor_data_missing(settings):
    service = RethusService(MockRethusAdapter(), settings)

    result = await service.validate_doctor(
        medico_nombre=None,
        registro_medico=None,
    )

    assert result.status == "skipped"
    assert result.message == SKIPPED_MESSAGE
    assert result.rethus is None


@pytest.mark.asyncio
async def test_rethus_service_returns_error_on_adapter_failure(settings):
    service = RethusService(FailingRethusAdapter(), settings)

    result = await service.validate_doctor(
        medico_nombre="ANA RODRIGUEZ",
        registro_medico="RM12345",
    )

    assert result.status == "error"
    assert result.message == ERROR_MESSAGE
    assert result.medico_nombre == "ANA RODRIGUEZ"
    assert result.registro_medico == "RM12345"


@pytest.mark.asyncio
async def test_rethus_service_returns_not_found_when_adapter_reports_it(settings):
    service = RethusService(MockRethusAdapter(), settings)

    result = await service.validate_doctor(
        medico_nombre="ANA RODRIGUEZ",
        registro_medico="RM99999",
    )

    assert result.status == "success"
    assert result.rethus == "NO_ENCONTRADO"


@pytest.mark.asyncio
async def test_rethus_service_returns_error_when_adapter_reports_error(settings):
    service = RethusService(MockRethusAdapter(), settings)

    result = await service.validate_doctor(
        medico_nombre="ANA RODRIGUEZ",
        registro_medico="RM000001",
    )

    assert result.status == "error"
    assert result.message == ERROR_MESSAGE
