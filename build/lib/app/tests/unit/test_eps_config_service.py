import pytest

from app.core.errors import BusinessRuleError
from app.services.eps_config_service import EpsConfigService
from app.tests.unit.test_rpa_contracts import FIXTURES_DIR, _load_json
from app.schemas.requests import AutomationJobRequest


@pytest.fixture
def eps_config_service() -> EpsConfigService:
    return EpsConfigService(FIXTURES_DIR / "eps_config.json")


def test_validate_radicacion_payload_matches_config(eps_config_service: EpsConfigService):
    payload = _load_json("job_radicacion.request.json")
    request = AutomationJobRequest.model_validate(payload)
    assert request.radicacion is not None

    entry = eps_config_service.validate_radicacion_payload(request.radicacion)

    assert entry.eps_code == "SANITAS"
    assert entry.adapter_key == "sanitas"


def test_validate_radicacion_payload_rejects_adapter_key_mismatch(
    eps_config_service: EpsConfigService,
):
    payload = _load_json("job_radicacion.request.json")
    payload["radicacion"]["adapter_key"] = "sura"
    request = AutomationJobRequest.model_validate(payload)
    assert request.radicacion is not None

    with pytest.raises(BusinessRuleError) as error_info:
        eps_config_service.validate_radicacion_payload(request.radicacion)

    assert error_info.value.code == "EPS_ADAPTER_KEY_MISMATCH"
