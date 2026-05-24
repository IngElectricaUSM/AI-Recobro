from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.core.config import Settings
from app.core.errors import BusinessRuleError
from app.core.logging import get_logger
from app.core.security import sanitize_url_for_log
from app.schemas.requests import AdjuntoPayload

logger = get_logger("evidence_service")

ALLOWED_ATTACHMENT_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
}


class EvidenceService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def download_primary_attachment(
        self,
        *,
        job_uuid: str,
        incapacidad_uuid: str,
        adjunto: AdjuntoPayload,
    ) -> str:
        self._validate_adjunto(adjunto)
        workspace_path = self._ensure_workspace(incapacidad_uuid, job_uuid)
        destination = workspace_path / adjunto.nombre_original

        safe_url = sanitize_url_for_log(str(adjunto.url_temporal))
        logger.info(
            "attachment_download_started",
            extra={
                "event": "attachment_download_started",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "evidence_service",
                "safe_metadata": {
                    "archivo_id": adjunto.archivo_id,
                    "mime_type": adjunto.mime_type,
                    "url_ref": safe_url,
                },
            },
        )

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.attachment_download_timeout_seconds
            ) as client:
                response = await client.get(str(adjunto.url_temporal))
                response.raise_for_status()
                content = response.content
        except httpx.HTTPError as error:
            logger.error(
                "attachment_download_failed",
                extra={
                    "event": "attachment_download_failed",
                    "job_uuid": job_uuid,
                    "incapacidad_uuid": incapacidad_uuid,
                    "component": "evidence_service",
                    "safe_metadata": {
                        "archivo_id": adjunto.archivo_id,
                        "reason": type(error).__name__,
                        "url_ref": safe_url,
                    },
                },
            )
            raise BusinessRuleError(
                code="ATTACHMENT_DOWNLOAD_FAILED",
                safe_detail="No fue posible descargar el adjunto desde la URL temporal",
                http_status=422,
                retryable=True,
                user_action_required=True,
            ) from error

        destination.write_bytes(content)

        logger.info(
            "attachment_download_finished",
            extra={
                "event": "attachment_download_finished",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "evidence_service",
                "safe_metadata": {
                    "archivo_id": adjunto.archivo_id,
                    "local_path": str(destination),
                    "size_bytes": len(content),
                },
            },
        )
        return str(destination)

    async def download_all_attachments(
        self,
        *,
        job_uuid: str,
        incapacidad_uuid: str,
        adjuntos: list[AdjuntoPayload],
    ) -> list[str]:
        local_paths: list[str] = []
        for adjunto in adjuntos:
            local_path = await self.download_primary_attachment(
                job_uuid=job_uuid,
                incapacidad_uuid=incapacidad_uuid,
                adjunto=adjunto,
            )
            local_paths.append(local_path)
        return local_paths

    def _validate_adjunto(self, adjunto: AdjuntoPayload) -> None:
        if adjunto.mime_type not in ALLOWED_ATTACHMENT_MIME_TYPES:
            raise BusinessRuleError(
                code="ATTACHMENT_MIME_NOT_ALLOWED",
                safe_detail="El tipo MIME del adjunto no está permitido",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        allowed_hosts = self._settings.attachment_allowed_hosts_list
        if allowed_hosts:
            host = urlparse(str(adjunto.url_temporal)).hostname
            if host not in allowed_hosts:
                raise BusinessRuleError(
                    code="ATTACHMENT_URL_NOT_ALLOWED",
                    safe_detail="La URL temporal del adjunto no está autorizada",
                    http_status=403,
                    retryable=False,
                    user_action_required=True,
                )

    def _ensure_workspace(self, incapacidad_uuid: str, job_uuid: str) -> Path:
        workspace_path = (
            Path(self._settings.job_workspace_root) / incapacidad_uuid / job_uuid
        )
        workspace_path.mkdir(parents=True, exist_ok=True)
        return workspace_path
