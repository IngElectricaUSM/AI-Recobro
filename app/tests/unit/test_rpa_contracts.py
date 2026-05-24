import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.errors import BusinessRuleError
from app.schemas.requests import AutomationJobRequest, RadicacionPayload
from app.schemas.rpa import (
    EpsConfigEntry,
    OcrAdresRethusCallbackSuccessPayload,
    RpaCallbackErrorPayload,
    RpaCallbackSuccessPayload,
)
from app.services.eps_config_service import EpsConfigService

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _load_json(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


@pytest.fixture
def eps_config_service() -> EpsConfigService:
    return EpsConfigService(FIXTURES_DIR / "eps_config.json")


def test_job_radicacion_request_fixture_validates_against_schema():
    payload = _load_json("job_radicacion.request.json")
    request = AutomationJobRequest.model_validate(payload)

    assert request.job.type == "eps_radicacion"
    assert request.incapacidad is not None
    assert request.incapacidad.uuid == "inc-456"
    assert request.medico is not None
    assert request.medico.nombre == "MEDICO TRATANTE"
    assert request.radicacion is not None
    assert request.radicacion.credencial_ref == "cred-999"
    assert request.radicacion.eps_code == "SANITAS"


def test_job_radicacion_success_response_fixture_validates_against_schema():
    payload = _load_json("job_radicacion.response.success.json")
    response = RpaCallbackSuccessPayload.model_validate(payload)

    assert response.result.radicacion.numero_radicado == "RAD-123456"
    assert response.result.radicacion.status == "success"
    assert len(response.result.radicacion.evidencias) == 1


def test_job_radicacion_error_response_fixture_validates_against_schema():
    payload = _load_json("job_radicacion.response.error.json")
    response = RpaCallbackErrorPayload.model_validate(payload)

    assert response.error.code == "PORTAL_TIMEOUT"
    assert response.error.step == "upload_document"
    assert len(response.evidencias) == 1


def test_job_ocr_adres_rethus_request_fixture_validates_against_schema():
    payload = _load_json("job_ocr_adres_rethus.request.json")
    request = AutomationJobRequest.model_validate(payload)

    assert request.job.type == "ocr_adres_rethus"
    assert request.caso_preliminar is not None
    assert request.caso_preliminar.uuid == "inc-456"
    assert request.resolve_incapacidad_uuid() == "inc-456"


def test_job_ocr_adres_rethus_success_response_fixture_validates_against_schema():
    payload = _load_json("job_ocr_adres_rethus.response.success.json")
    response = OcrAdresRethusCallbackSuccessPayload.model_validate(payload)

    assert response.result.ocr.status == "processed"
    assert response.result.adres.eps_encontrada == "SANITAS"
    assert response.result.rethus.medico is not None
    assert response.result.rethus.medico.rethus == "VALIDADO"


def test_eps_config_loads_eight_eps_entries(eps_config_service: EpsConfigService):
    assert len(eps_config_service.entries) == 8


def test_sanitas_max_file_size_is_12288(eps_config_service: EpsConfigService):
    assert eps_config_service.get_max_file_size_kb("SANITAS") == 12288


def test_compensar_max_file_size_is_900(eps_config_service: EpsConfigService):
    assert eps_config_service.get_max_file_size_kb("COMPENSAR") == 900


def test_unknown_eps_code_raises_controlled_error(eps_config_service: EpsConfigService):
    with pytest.raises(BusinessRuleError) as error_info:
        eps_config_service.get_eps_config("UNKNOWN_EPS")

    assert error_info.value.code == "EPS_CONFIG_NOT_FOUND"


def test_file_size_exceeded_for_compensar(eps_config_service: EpsConfigService):
    payload = _load_json("job_radicacion.request.json")
    payload["radicacion"]["eps_code"] = "COMPENSAR"
    payload["radicacion"]["adapter_key"] = "compensar"
    payload["radicacion"]["max_file_size_kb"] = 900
    payload["adjuntos"][0]["size_kb"] = 950
    request = AutomationJobRequest.model_validate(payload)

    with pytest.raises(BusinessRuleError) as error_info:
        eps_config_service.validate_rpa_job(request)

    assert error_info.value.code == "FILE_SIZE_EXCEEDED"


def test_radicacion_payload_rejects_plain_password_field():
    with pytest.raises(ValidationError):
        RadicacionPayload.model_validate(
            {
                "eps_code": "SANITAS",
                "portal_url": "https://www.epssanitas.com/portal",
                "adapter_key": "sanitas",
                "max_file_size_kb": 12288,
                "credencial_ref": "cred-999",
                "password": "secret",
            }
        )


def test_rpa_job_requires_credencial_ref(eps_config_service: EpsConfigService):
    payload = _load_json("job_radicacion.request.json")
    request = AutomationJobRequest.model_validate(payload)
    assert request.radicacion is not None
    request = request.model_copy(
        update={
            "radicacion": request.radicacion.model_copy(update={"credencial_ref": "   "}),
        }
    )

    with pytest.raises(BusinessRuleError) as error_info:
        eps_config_service.validate_rpa_job(request)

    assert error_info.value.code == "MISSING_CREDENTIAL_REF"


def test_eps_config_entry_model_has_required_fields():
    entry = EpsConfigEntry.model_validate(
        {
            "eps_code": "SANITAS",
            "name": "EPS Sanitas",
            "portal_url": "https://example.com",
            "max_file_size_kb": 12288,
            "adapter_key": "sanitas",
            "status": "active",
            "notes": None,
        }
    )

    assert entry.adapter_key == "sanitas"
    assert entry.max_file_size_kb == 12288
