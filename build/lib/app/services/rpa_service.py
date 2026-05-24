from pathlib import Path

from app.adapters.eps.factory import get_eps_adapter
from app.core.config import Settings
from app.core.errors import BusinessRuleError
from app.core.logging import get_logger
from app.domain.enums import JobType
from app.domain.rpa_models import RpaContext
from app.schemas.callbacks import RpaResult
from app.schemas.requests import AutomationJobRequest, RPA_JOB_TYPES
from app.services.eps_config_service import EpsConfigService

logger = get_logger("rpa_service")


class RpaService:
    def __init__(self, eps_config_service: EpsConfigService, settings: Settings) -> None:
        self._eps_config_service = eps_config_service
        self._settings = settings

    async def process_rpa_job(
        self,
        request: AutomationJobRequest,
        *,
        attachment_paths: list[str] | None = None,
    ) -> RpaResult:
        self._validate_job_type(request)
        self._validate_rpa_payload(request)
        self._eps_config_service.validate_rpa_job(request)

        workspace_path = self._build_workspace_path(request)
        context = self._build_context(request, workspace_path, attachment_paths or [])

        logger.info(
            "rpa_execution_started",
            extra={
                "event": "rpa_execution_started",
                "job_uuid": context.job_uuid,
                "incapacidad_uuid": context.incapacidad_uuid,
                "component": "rpa_service",
                "safe_metadata": {
                    "flow_type": context.flow_type.value,
                    "adapter_key": context.radicacion.adapter_key,
                    "eps_code": context.radicacion.eps_code,
                },
            },
        )

        adapter = get_eps_adapter(
            context.radicacion.adapter_key,
            context.flow_type,
            allow_mock=self._settings.eps_use_mock_adapters,
        )
        await adapter.validate_preconditions(context)
        result = await adapter.run(context)

        logger.info(
            "rpa_execution_finished",
            extra={
                "event": "rpa_execution_finished",
                "job_uuid": context.job_uuid,
                "incapacidad_uuid": context.incapacidad_uuid,
                "component": "rpa_service",
                "safe_metadata": {
                    "status": result.status,
                    "eps": result.eps,
                },
            },
        )
        return result

    @staticmethod
    def _validate_job_type(request: AutomationJobRequest) -> None:
        if request.job.type not in RPA_JOB_TYPES:
            raise BusinessRuleError(
                code="UNSUPPORTED_JOB_TYPE",
                safe_detail="El tipo de job no es un flujo RPA soportado",
                http_status=422,
                retryable=False,
                user_action_required=False,
            )

    @staticmethod
    def _validate_rpa_payload(request: AutomationJobRequest) -> None:
        if request.radicacion is None:
            raise BusinessRuleError(
                code="MISSING_RADICACION_PAYLOAD",
                safe_detail="El job RPA requiere datos de radicación",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if not request.radicacion.eps_code.strip():
            raise BusinessRuleError(
                code="MISSING_EPS_CODE",
                safe_detail="El job RPA requiere eps_code",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if not request.radicacion.adapter_key.strip():
            raise BusinessRuleError(
                code="MISSING_ADAPTER_KEY",
                safe_detail="El job RPA requiere adapter_key",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if not request.radicacion.credencial_ref.strip():
            raise BusinessRuleError(
                code="MISSING_CREDENTIAL_REF",
                safe_detail="El job RPA requiere una referencia de credencial EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if request.incapacidad is None:
            raise BusinessRuleError(
                code="MISSING_INCAPACIDAD_PAYLOAD",
                safe_detail="El job RPA requiere datos de incapacidad",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

    def _build_workspace_path(self, request: AutomationJobRequest) -> str:
        incapacidad_uuid = request.resolve_incapacidad_uuid()
        workspace_path = (
            Path(self._settings.job_workspace_root) / incapacidad_uuid / request.job.uuid
        )
        workspace_path.mkdir(parents=True, exist_ok=True)
        return str(workspace_path)

    @staticmethod
    def _build_context(
        request: AutomationJobRequest,
        workspace_path: str,
        attachment_paths: list[str],
    ) -> RpaContext:
        assert request.incapacidad is not None
        assert request.radicacion is not None
        return RpaContext(
            job_uuid=request.job.uuid,
            incapacidad_uuid=request.resolve_incapacidad_uuid(),
            flow_type=request.job.type,
            empresa=request.empresa,
            trabajador=request.trabajador,
            incapacidad=request.incapacidad,
            medico=request.medico,
            radicacion=request.radicacion,
            adjuntos=request.adjuntos,
            workspace_path=workspace_path,
            attachment_paths=attachment_paths,
        )
