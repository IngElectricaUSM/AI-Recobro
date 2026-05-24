from datetime import datetime, timezone
from typing import Any

import httpx
from pydantic import HttpUrl

from app.core.config import Settings
from app.core.logging import get_logger
from app.domain.enums import JobEvent, JobStatus

logger = get_logger("callback_service")


class CallbackService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send_event(
        self,
        *,
        callback_url: HttpUrl | str,
        job_uuid: str,
        incapacidad_uuid: str,
        event: JobEvent,
        status: JobStatus,
        progress: int,
        message: str,
        result_partial: dict[str, Any] | None = None,
    ) -> None:
        payload = {
            "job_uuid": job_uuid,
            "incapacidad_uuid": incapacidad_uuid,
            "event": event.value,
            "status": status.value,
            "progress": progress,
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "result_partial": result_partial,
        }
        await self._post_callback(str(callback_url), payload)

    async def send_final_event(
        self,
        *,
        callback_url: HttpUrl | str,
        job_uuid: str,
        incapacidad_uuid: str,
        event: JobEvent,
        status: JobStatus,
        progress: int,
        message: str,
        result: dict[str, Any] | None = None,
        error: dict[str, Any] | None = None,
        evidences: list[dict[str, Any]] | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "job_uuid": job_uuid,
            "incapacidad_uuid": incapacidad_uuid,
            "event": event.value,
            "status": status.value,
            "progress": progress,
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "evidences": evidences or [],
        }
        if result is not None:
            payload["result"] = result
        if error is not None:
            payload["error"] = error
        await self._post_callback(str(callback_url), payload)

    async def _post_callback(self, callback_url: str, payload: dict[str, Any]) -> None:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    callback_url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self._settings.callback_token}",
                        "Content-Type": "application/json",
                    },
                )
                response.raise_for_status()
        except httpx.HTTPError as error:
            logger.error(
                "callback_failed",
                extra={
                    "event": "callback_failed",
                    "job_uuid": payload.get("job_uuid"),
                    "incapacidad_uuid": payload.get("incapacidad_uuid"),
                    "safe_metadata": {"reason": type(error).__name__},
                },
            )
