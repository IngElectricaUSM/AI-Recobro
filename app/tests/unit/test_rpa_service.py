import json
from pathlib import Path

import pytest

from app.adapters.eps.mock import MOCK_INVALID_CREDENTIAL_REF, MOCK_PORTAL_FAIL_CREDENTIAL_REF
from app.core.config import Settings
from app.core.errors import BusinessRuleError
from app.domain.enums import JobType
from app.schemas.requests import AutomationJobRequest
from app.services.eps_config_service import EpsConfigService
from app.services.rpa_service import RpaService

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _load_json(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


@pytest.fixture
def rpa_service(tmp_path: Path) -> RpaService:
    settings = Settings(
        job_workspace_root=str(tmp_path / "jobs"),
        eps_config_path=str(FIXTURES_DIR / "eps_config.json"),
        eps_use_mock_adapters=True,
    )
    return RpaService(EpsConfigService(settings.eps_config_path), settings)


def _radicacion_request(**overrides) -> AutomationJobRequest:
    payload = _load_json("job_radicacion.request.json")
    payload.update(overrides)
    return AutomationJobRequest.model_validate(payload)


@pytest.mark.asyncio
async def test_process_rpa_job_success_for_sanitas_radicacion(rpa_service: RpaService):
    request = _radicacion_request()

    result = await rpa_service.process_rpa_job(request, attachment_paths=["/tmp/incapacidad.pdf"])

    assert result.status == "success"
    assert result.eps == "SANITAS"
    assert result.flow_type == "eps_radicacion"
    assert result.numero_radicado == "RAD-123456"
    assert result.screenshot_final is not None


@pytest.mark.asyncio
async def test_process_rpa_job_success_for_solicitud_transcripcion(rpa_service: RpaService):
    payload = _load_json("job_radicacion.request.json")
    payload["job"]["type"] = "solicitud_transcripcion"
    request = AutomationJobRequest.model_validate(payload)

    result = await rpa_service.process_rpa_job(request)

    assert result.status == "success"
    assert result.flow_type == "solicitud_transcripcion"
    assert result.numero_radicado == "SOL-123456"


@pytest.mark.asyncio
async def test_process_rpa_job_rejects_missing_credencial_ref(rpa_service: RpaService):
    request = _radicacion_request()
    assert request.radicacion is not None
    request = request.model_copy(
        update={
            "radicacion": request.radicacion.model_copy(update={"credencial_ref": "   "}),
        }
    )

    with pytest.raises(BusinessRuleError) as error_info:
        await rpa_service.process_rpa_job(request)

    assert error_info.value.code == "MISSING_CREDENTIAL_REF"


@pytest.mark.asyncio
async def test_process_rpa_job_rejects_missing_eps_code(rpa_service: RpaService):
    request = _radicacion_request()
    assert request.radicacion is not None
    request = request.model_copy(
        update={
            "radicacion": request.radicacion.model_copy(update={"eps_code": "   "}),
        }
    )

    with pytest.raises(BusinessRuleError) as error_info:
        await rpa_service.process_rpa_job(request)

    assert error_info.value.code == "MISSING_EPS_CODE"


@pytest.mark.asyncio
async def test_process_rpa_job_rejects_missing_adapter_key(rpa_service: RpaService):
    request = _radicacion_request()
    assert request.radicacion is not None
    request = request.model_copy(
        update={
            "radicacion": request.radicacion.model_copy(update={"adapter_key": "   "}),
        }
    )

    with pytest.raises(BusinessRuleError) as error_info:
        await rpa_service.process_rpa_job(request)

    assert error_info.value.code == "MISSING_ADAPTER_KEY"


@pytest.mark.asyncio
async def test_process_rpa_job_rejects_file_size_exceeded(rpa_service: RpaService):
    payload = _load_json("job_radicacion.request.json")
    payload["radicacion"]["eps_code"] = "COMPENSAR"
    payload["radicacion"]["adapter_key"] = "compensar"
    payload["radicacion"]["max_file_size_kb"] = 900
    payload["adjuntos"][0]["size_kb"] = 950
    request = AutomationJobRequest.model_validate(payload)

    with pytest.raises(BusinessRuleError) as error_info:
        await rpa_service.process_rpa_job(request)

    assert error_info.value.code == "FILE_SIZE_EXCEEDED"


@pytest.mark.asyncio
async def test_process_rpa_job_rejects_invalid_credentials(rpa_service: RpaService):
    request = _radicacion_request()
    assert request.radicacion is not None
    request = request.model_copy(
        update={
            "radicacion": request.radicacion.model_copy(
                update={"credencial_ref": MOCK_INVALID_CREDENTIAL_REF}
            ),
        }
    )

    with pytest.raises(BusinessRuleError) as error_info:
        await rpa_service.process_rpa_job(request)

    assert error_info.value.code == "EPS_CREDENTIALS_INVALID"


@pytest.mark.asyncio
async def test_process_rpa_job_returns_error_result_for_portal_failure(rpa_service: RpaService):
    request = _radicacion_request()
    assert request.radicacion is not None
    request = request.model_copy(
        update={
            "radicacion": request.radicacion.model_copy(
                update={"credencial_ref": MOCK_PORTAL_FAIL_CREDENTIAL_REF}
            ),
        }
    )

    result = await rpa_service.process_rpa_job(request)

    assert result.status == "error"
    assert result.error is not None
    assert result.error.code == "EPS_PORTAL_UNAVAILABLE"
    assert result.screenshot_final is not None


@pytest.mark.asyncio
async def test_process_rpa_job_rejects_unsupported_job_type(rpa_service: RpaService):
    payload = _load_json("job_ocr_adres_rethus.request.json")
    request = AutomationJobRequest.model_validate(payload)

    with pytest.raises(BusinessRuleError) as error_info:
        await rpa_service.process_rpa_job(request)

    assert error_info.value.code == "UNSUPPORTED_JOB_TYPE"


@pytest.mark.asyncio
async def test_process_rpa_job_rejects_flow_not_supported(rpa_service: RpaService):
    payload = _load_json("job_radicacion.request.json")
    payload["job"]["type"] = "solicitud_transcripcion"
    payload["radicacion"]["eps_code"] = "SURA"
    payload["radicacion"]["adapter_key"] = "sura"
    payload["radicacion"]["max_file_size_kb"] = 4096
    request = AutomationJobRequest.model_validate(payload)

    with pytest.raises(BusinessRuleError) as error_info:
        await rpa_service.process_rpa_job(request)

    assert error_info.value.code == "EPS_FLOW_NOT_SUPPORTED"
