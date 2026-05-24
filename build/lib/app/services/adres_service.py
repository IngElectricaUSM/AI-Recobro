import asyncio
from datetime import date

from app.adapters.adres.base import AdresAdapter
from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.callbacks import AdresResult
from app.services.field_extraction_service import normalize_eps

logger = get_logger("adres_service")

SKIPPED_MESSAGE = "ADRES validation skipped because required data is missing"
ERROR_MESSAGE = "ADRES validation failed"


class AdresService:
    def __init__(self, adapter: AdresAdapter, settings: Settings) -> None:
        self._adapter = adapter
        self._settings = settings

    async def validate_eps(
        self,
        *,
        tipo_documento: str | None,
        numero_documento: str | None,
        fecha_inicio: date | None,
        eps_detectada: str | None,
        job_uuid: str | None = None,
        incapacidad_uuid: str | None = None,
    ) -> AdresResult:
        if fecha_inicio is None:
            return self._skipped_result(reason="missing_start_date")

        if not tipo_documento or not numero_documento:
            return self._skipped_result(reason="missing_worker_document")

        logger.info(
            "adres_validation_started",
            extra={
                "event": "adres_validation_started",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "adres_service",
                "safe_metadata": {
                    "tipo_documento": tipo_documento,
                },
            },
        )

        try:
            adapter_result = await asyncio.wait_for(
                self._adapter.validate_eps(tipo_documento, numero_documento, fecha_inicio),
                timeout=self._settings.adres_timeout_seconds,
            )
        except TimeoutError:
            logger.error(
                "adres_validation_timeout",
                extra={
                    "event": "adres_validation_timeout",
                    "job_uuid": job_uuid,
                    "incapacidad_uuid": incapacidad_uuid,
                    "component": "adres_service",
                },
            )
            return AdresResult(status="error", message=ERROR_MESSAGE)
        except Exception:
            logger.error(
                "adres_validation_failed",
                extra={
                    "event": "adres_validation_failed",
                    "job_uuid": job_uuid,
                    "incapacidad_uuid": incapacidad_uuid,
                    "component": "adres_service",
                },
            )
            return AdresResult(status="error", message=ERROR_MESSAGE)

        result = self._enrich_with_document_match(adapter_result, eps_detectada)

        logger.info(
            "adres_validation_finished",
            extra={
                "event": "adres_validation_finished",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "adres_service",
                "safe_metadata": {
                    "status": result.status,
                    "eps_encontrada": result.eps_encontrada,
                    "matches_document_eps": result.matches_document_eps,
                },
            },
        )
        return result

    @staticmethod
    def _skipped_result(*, reason: str) -> AdresResult:
        logger.info(
            "adres_validation_skipped",
            extra={
                "event": "adres_validation_skipped",
                "component": "adres_service",
                "safe_metadata": {"reason": reason},
            },
        )
        return AdresResult(status="skipped", message=SKIPPED_MESSAGE)

    @staticmethod
    def _enrich_with_document_match(
        adapter_result: AdresResult,
        eps_detectada: str | None,
    ) -> AdresResult:
        if adapter_result.status != "success" or adapter_result.eps_encontrada is None:
            return adapter_result

        normalized_detected = normalize_eps(eps_detectada)
        normalized_found = normalize_eps(adapter_result.eps_encontrada)
        if normalized_detected is None or normalized_found is None:
            return adapter_result.model_copy(update={"matches_document_eps": None})

        matches = normalized_detected == normalized_found
        return adapter_result.model_copy(update={"matches_document_eps": matches})
