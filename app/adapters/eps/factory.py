from app.adapters.eps.base import BaseEpsAdapter
from app.adapters.eps.mock import MockNuevaEpsAdapter, MockSanitasEpsAdapter, MockSuraEpsAdapter
from app.adapters.eps.sanitas import SanitasAdapter
from app.core.errors import BusinessRuleError
from app.domain.enums import JobType

_MOCK_ADAPTER_CLASSES: dict[str, type] = {
    "sanitas": MockSanitasEpsAdapter,
    "sura": MockSuraEpsAdapter,
    "nueva_eps": MockNuevaEpsAdapter,
}

_REAL_ADAPTER_CLASSES: dict[str, type] = {
    "sanitas": SanitasAdapter,
}


def get_eps_adapter(
    adapter_key: str,
    flow_type: JobType,
    *,
    allow_mock: bool = True,
) -> BaseEpsAdapter:
    normalized_key = adapter_key.strip().lower()
    adapter_class = _MOCK_ADAPTER_CLASSES.get(normalized_key) if allow_mock else None
    if adapter_class is None:
        adapter_class = _REAL_ADAPTER_CLASSES.get(normalized_key)

    if adapter_class is None:
        raise BusinessRuleError(
            code="EPS_ADAPTER_NOT_FOUND",
            safe_detail="No existe adaptador activo para la EPS indicada",
            http_status=422,
            retryable=False,
            user_action_required=True,
        )

    adapter = adapter_class()
    if flow_type not in adapter.supported_flows:
        raise BusinessRuleError(
            code="EPS_FLOW_NOT_SUPPORTED",
            safe_detail="El adaptador EPS no soporta el flujo solicitado",
            http_status=422,
            retryable=False,
            user_action_required=True,
        )

    return adapter
