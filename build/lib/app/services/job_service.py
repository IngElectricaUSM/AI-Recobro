import asyncio
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.session import Session

from app.core.config import Settings
from app.core.errors import BusinessRuleError
from app.core.logging import get_logger
from app.data.daos.automation_job_dao import AutomationJobDao
from app.data.daos.job_attachment_dao import JobAttachmentDao
from app.data.daos.job_workspace_dao import JobWorkspaceDao
from app.data.database import session_scope
from app.data.dtos.persistence import (
    AutomationJobCreateDTO,
    JobAttachmentCreateDTO,
    JobWorkspaceCreateDTO,
)
from app.domain.rules import validate_accept_job_request
from app.schemas.requests import AutomationJobRequest
from app.schemas.responses import AcceptedJobResponse
from app.services.eps_config_service import EpsConfigService

logger = get_logger("job_service")


class JobService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def accept_job(self, request: AutomationJobRequest) -> AcceptedJobResponse:
        eps_config_service = EpsConfigService(self._settings.eps_config_path)
        validate_accept_job_request(
            request,
            self._settings.callback_allowed_hosts_list,
            eps_config_service=eps_config_service,
        )
        accepted_at = datetime.now(timezone.utc)
        job = await asyncio.to_thread(self._persist_accepted_job, request, accepted_at)

        logger.info(
            "job_accepted",
            extra={
                "event": "job_accepted",
                "job_uuid": job.uuid,
                "incapacidad_uuid": job.incapacidad_uuid,
                "component": "job_service",
            },
        )

        return AcceptedJobResponse(
            job_uuid=job.uuid,
            incapacidad_uuid=job.incapacidad_uuid,
            status="accepted",
            message="Job aceptado para procesamiento",
            accepted_at=job.accepted_at,
        )

    def _persist_accepted_job(
        self,
        request: AutomationJobRequest,
        accepted_at: datetime,
    ):
        job_uuid = request.job.uuid
        incapacidad_uuid = request.resolve_incapacidad_uuid()

        with session_scope(self._session_factory) as session:
            job_dao = AutomationJobDao(session)
            if job_dao.exists_by_uuid(job_uuid):
                raise BusinessRuleError(
                    code="JOB_ALREADY_ACCEPTED",
                    safe_detail="El job ya fue aceptado previamente",
                    http_status=409,
                    retryable=False,
                    user_action_required=False,
                )

            job = job_dao.create(
                AutomationJobCreateDTO(
                    uuid=job_uuid,
                    incapacidad_uuid=incapacidad_uuid,
                    job_type=request.job.type,
                    callback_url=str(request.job.callback_url),
                    accepted_at=accepted_at,
                )
            )

            workspace_path = (
                Path(self._settings.job_workspace_root) / incapacidad_uuid / job_uuid
            )
            workspace_path.mkdir(parents=True, exist_ok=True)

            JobWorkspaceDao(session).create(
                JobWorkspaceCreateDTO(
                    job_uuid=job_uuid,
                    root_path=str(workspace_path),
                )
            )

            attachment_payloads = [
                JobAttachmentCreateDTO(
                    job_uuid=job_uuid,
                    archivo_id=adjunto.archivo_id,
                    attachment_type=adjunto.tipo,
                    nombre_original=adjunto.nombre_original,
                    mime_type=adjunto.mime_type,
                    size_kb=adjunto.size_kb,
                )
                for adjunto in request.adjuntos
            ]
            JobAttachmentDao(session).create_many(attachment_payloads)

        return job
