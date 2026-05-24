from urllib.parse import urlparse

from app.core.errors import BusinessRuleError
from app.domain.enums import JobType
from app.schemas.requests import AdjuntoPayload, AutomationJobRequest, RPA_JOB_TYPES

OCR_LOW_CONFIDENCE_THRESHOLD = 0.75

EPS_MAX_FILE_SIZE_KB: dict[str, int] = {
    "COMPENSAR": 900,
    "SURA": 4096,
    "COOSALUD": 1126,
    "SANITAS": 12288,
    "NUEVA_EPS": 10240,
    "SALUD_TOTAL": 4096,
    "FAMISANAR": 5120,
    "MUTUAL_SER": 1024,
}


def get_eps_max_file_size_kb(eps_code: str | None) -> int:
    if eps_code is None:
        return 4096
    normalized = eps_code.upper().replace(" ", "_")
    return EPS_MAX_FILE_SIZE_KB.get(normalized, 4096)


def validate_accept_job_request(
    request: AutomationJobRequest,
    callback_allowed_hosts: list[str],
    eps_config_service: object | None = None,
) -> None:
    validate_required_attachments(request.adjuntos)
    validate_callback_url(str(request.job.callback_url), callback_allowed_hosts)

    if request.job.type in RPA_JOB_TYPES:
        if eps_config_service is None:
            msg = "EpsConfigService es obligatorio para validar jobs RPA"
            raise ValueError(msg)
        eps_config_service.validate_rpa_job(request)


def validate_required_attachments(adjuntos: list[AdjuntoPayload]) -> None:
    if not adjuntos:
        raise BusinessRuleError(
            code="MISSING_ATTACHMENTS",
            safe_detail="Debe existir al menos un adjunto",
            http_status=422,
            user_action_required=True,
        )


def validate_callback_url(callback_url: str, allowed_hosts: list[str]) -> None:
    callback_host = urlparse(callback_url).hostname
    if callback_host not in allowed_hosts:
        raise BusinessRuleError(
            code="CALLBACK_URL_NOT_ALLOWED",
            safe_detail="La URL de callback no está autorizada",
            http_status=403,
            user_action_required=False,
        )
