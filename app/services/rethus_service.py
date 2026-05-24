import asyncio

from app.adapters.rethus.base import RethusAdapter
from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.callbacks import RethusResult

logger = get_logger("rethus_service")

SKIPPED_MESSAGE = "RETHUS validation skipped because required doctor data is missing"
ERROR_MESSAGE = "RETHUS validation failed"


class RethusService:
    def __init__(self, adapter: RethusAdapter, settings: Settings) -> None:
        self._adapter = adapter
        self._settings = settings

    async def validate_doctor(
        self,
        *,
        medico_nombre: str | None,
        registro_medico: str | None,
        job_uuid: str | None = None,
        incapacidad_uuid: str | None = None,
    ) -> RethusResult:
        if not self._has_minimum_doctor_data(medico_nombre, registro_medico):
            return self._skipped_result()

        logger.info(
            "rethus_validation_started",
            extra={
                "event": "rethus_validation_started",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "rethus_service",
            },
        )

        try:
            adapter_result = await asyncio.wait_for(
                self._adapter.validate_doctor(medico_nombre, registro_medico),
                timeout=self._settings.rethus_timeout_seconds,
            )
        except TimeoutError:
            logger.error(
                "rethus_validation_timeout",
                extra={
                    "event": "rethus_validation_timeout",
                    "job_uuid": job_uuid,
                    "incapacidad_uuid": incapacidad_uuid,
                    "component": "rethus_service",
                },
            )
            return self._error_result(medico_nombre, registro_medico)
        except Exception:
            logger.error(
                "rethus_validation_failed",
                extra={
                    "event": "rethus_validation_failed",
                    "job_uuid": job_uuid,
                    "incapacidad_uuid": incapacidad_uuid,
                    "component": "rethus_service",
                },
            )
            return self._error_result(medico_nombre, registro_medico)

        result = self._enrich_with_doctor_fields(adapter_result, medico_nombre, registro_medico)

        logger.info(
            "rethus_validation_finished",
            extra={
                "event": "rethus_validation_finished",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "rethus_service",
                "safe_metadata": {
                    "status": result.status,
                    "rethus": result.rethus,
                },
            },
        )
        return result

    @staticmethod
    def _has_minimum_doctor_data(
        medico_nombre: str | None,
        registro_medico: str | None,
    ) -> bool:
        return bool((medico_nombre or "").strip() or (registro_medico or "").strip())

    @staticmethod
    def _skipped_result() -> RethusResult:
        logger.info(
            "rethus_validation_skipped",
            extra={
                "event": "rethus_validation_skipped",
                "component": "rethus_service",
                "safe_metadata": {"reason": "missing_doctor_data"},
            },
        )
        return RethusResult(status="skipped", message=SKIPPED_MESSAGE)

    @staticmethod
    def _error_result(
        medico_nombre: str | None,
        registro_medico: str | None,
    ) -> RethusResult:
        return RethusResult(
            status="error",
            medico_nombre=medico_nombre,
            registro_medico=registro_medico,
            message=ERROR_MESSAGE,
        )

    @staticmethod
    def _enrich_with_doctor_fields(
        adapter_result: RethusResult,
        medico_nombre: str | None,
        registro_medico: str | None,
    ) -> RethusResult:
        if adapter_result.status == "error":
            return adapter_result.model_copy(
                update={
                    "medico_nombre": adapter_result.medico_nombre or medico_nombre,
                    "registro_medico": adapter_result.registro_medico or registro_medico,
                    "message": adapter_result.message or ERROR_MESSAGE,
                }
            )

        return adapter_result.model_copy(
            update={
                "medico_nombre": adapter_result.medico_nombre or medico_nombre,
                "registro_medico": adapter_result.registro_medico or registro_medico,
            }
        )
