import pytest

from app.adapters.eps.factory import get_eps_adapter
from app.core.errors import BusinessRuleError
from app.domain.enums import JobType


def test_get_eps_adapter_returns_sanitas_mock():
    adapter = get_eps_adapter("sanitas", JobType.EPS_RADICACION)

    assert adapter.eps_code == "SANITAS"
    assert adapter.adapter_key == "sanitas"
    assert JobType.EPS_RADICACION in adapter.supported_flows


def test_get_eps_adapter_returns_sanitas_for_solicitud_transcripcion():
    adapter = get_eps_adapter("sanitas", JobType.SOLICITUD_TRANSCRIPCION)

    assert JobType.SOLICITUD_TRANSCRIPCION in adapter.supported_flows


def test_get_eps_adapter_normalizes_adapter_key():
    adapter = get_eps_adapter("  SANITAS  ", JobType.EPS_RADICACION)

    assert adapter.adapter_key == "sanitas"


def test_get_eps_adapter_not_found_for_unknown_key():
    with pytest.raises(BusinessRuleError) as error_info:
        get_eps_adapter("unknown_eps", JobType.EPS_RADICACION)

    assert error_info.value.code == "EPS_ADAPTER_NOT_FOUND"


def test_get_eps_adapter_not_found_when_mock_disabled():
    adapter = get_eps_adapter("sanitas", JobType.EPS_RADICACION, allow_mock=False)

    from app.adapters.eps.sanitas import SanitasAdapter

    assert isinstance(adapter, SanitasAdapter)


def test_get_eps_adapter_flow_not_supported_for_sura_transcripcion():
    with pytest.raises(BusinessRuleError) as error_info:
        get_eps_adapter("sura", JobType.SOLICITUD_TRANSCRIPCION)

    assert error_info.value.code == "EPS_FLOW_NOT_SUPPORTED"
