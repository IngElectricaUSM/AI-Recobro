"""Adapter web ADRES — fuente oficial https://www.adres.gov.co/consulte-su-eps."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import date
from typing import Any

from app.adapters.adres.captcha_detection import (
    CaptchaPortalAssessment,
    assess_captcha_portal_state,
    sanitize_body_text_sample,
)
from app.adapters.adres.portal_consultation import (
    DEFAULT_POPUP_WAIT_TIMEOUT_MS,
    ConsultationCaptureError,
    FormFillError,
    ParsedAdresConsultation,
    fill_consultation_form,
    find_consultation_frame,
    submit_and_capture_consultation_result,
)
from app.adapters.verification.base import (
    VerificationChallengeContext,
    VerificationChallengeHandler,
    VerificationChallengeSource,
)
from app.core.config import Settings
from app.core.errors import AdresProviderError, VerificationChallengeError
from app.core.logging import get_logger
from app.schemas.callbacks import AdresResult

logger = get_logger("adres_web_adapter")

DEFAULT_ADRES_SOURCE_URL = "https://www.adres.gov.co/consulte-su-eps"
CAPTCHA_REQUIRED_DETAIL = "La consulta ADRES requiere captcha o validación humana"
ACCESS_BLOCKED_DETAIL = "La fuente ADRES bloqueó o restringió el acceso automatizado"
UNSUPPORTED_RESULT_DETAIL = "No fue posible interpretar un resultado visible de forma segura"
FORM_UNAVAILABLE_DETAIL = "No fue posible localizar el formulario de consulta ADRES"
FORM_FILL_FAILED_DETAIL = "No fue posible diligenciar el número de documento en el formulario ADRES"
FORM_SUBMIT_FAILED_DETAIL = "No fue posible ejecutar la consulta ADRES desde el formulario"
PORTAL_TIMEOUT_DETAIL = "La consulta ADRES no respondió dentro del tiempo esperado"

PortalPageFactory = Callable[[], Awaitable[tuple[Any, Callable[[], Awaitable[None]] | None]]]


class AdresWebAdapter:
    """Adapter para la consulta web oficial de ADRES."""

    def __init__(
        self,
        settings: Settings,
        *,
        portal_page_factory: PortalPageFactory | None = None,
        verification_challenge_handler: VerificationChallengeHandler | None = None,
    ) -> None:
        self._source_url = settings.adres_source_url.strip() or DEFAULT_ADRES_SOURCE_URL
        self._timeout_seconds = settings.adres_timeout_seconds
        self._portal_page_factory = portal_page_factory
        self._verification_handler = verification_challenge_handler
        self._ensure_source_url_configured()

    def _ensure_source_url_configured(self) -> None:
        if not self._source_url:
            msg = "ADRES_SOURCE_URL no está configurada"
            raise AdresProviderError(code="ADRES_PROVIDER_NOT_SUPPORTED", safe_detail=msg)

    @property
    def source_url(self) -> str:
        return self._source_url

    async def validate_eps(
        self,
        tipo_documento: str,
        numero_documento: str,
        fecha_inicio: date,
    ) -> AdresResult:
        page, cleanup = await self._acquire_portal_page()
        try:
            consultation_frame = find_consultation_frame(page)
            assessment = await self._assess_portal(page, consultation_frame)
            self._log_portal_assessment(assessment, tipo_documento=tipo_documento)

            if self._verification_handler is not None and assessment.captcha_required:
                await self._resolve_verification_challenge(
                    page,
                    assessment,
                    tipo_documento=tipo_documento,
                )

            if assessment.captcha_required:
                raise build_captcha_required_error()

            if not assessment.consultation_form_available:
                raise build_form_unavailable_error()

            try:
                filled = await fill_consultation_form(
                    consultation_frame,
                    tipo_documento=tipo_documento,
                    numero_documento=numero_documento,
                    fecha_inicio=fecha_inicio,
                )
            except FormFillError as error:
                self._log_form_fill_failed(error.safe_metadata, tipo_documento=tipo_documento)
                raise build_form_fill_failed_error() from error
            if not filled:
                raise build_form_unavailable_error()

            try:
                parsed = await submit_and_capture_consultation_result(
                    page,
                    consultation_frame,
                    popup_wait_timeout_ms=min(
                        DEFAULT_POPUP_WAIT_TIMEOUT_MS,
                        int(self._timeout_seconds * 1_000),
                    ),
                    popup_load_timeout_ms=max(
                        int(self._timeout_seconds * 1_000) - DEFAULT_POPUP_WAIT_TIMEOUT_MS,
                        5_000,
                    ),
                )
            except ConsultationCaptureError as error:
                if error.code == "ADRES_FORM_SUBMIT_FAILED":
                    self._log_form_submit_failed(
                        error.safe_metadata or {},
                        tipo_documento=tipo_documento,
                    )
                raise _build_capture_error(error) from error
            except Exception as error:
                if _is_timeout_error(error):
                    raise build_portal_timeout_error() from error
                raise build_unavailable_error() from error

            post_submit_assessment = await self._assess_portal(page, consultation_frame)
            if post_submit_assessment.captcha_required:
                raise build_captcha_required_error()

            result = _build_success_result(parsed)
            self._log_consultation_finished(parsed, tipo_documento=tipo_documento)
            return result
        finally:
            if cleanup is not None:
                await cleanup()

    def _log_form_submit_failed(
        self,
        safe_metadata: dict[str, Any],
        *,
        tipo_documento: str,
    ) -> None:
        logger.warning(
            "adres_form_submit_failed",
            extra={
                "event": "adres_form_submit_failed",
                "component": "adres_web_adapter",
                "safe_metadata": {
                    "source_host": _safe_host(self._source_url),
                    "tipo_documento": tipo_documento,
                    **safe_metadata,
                },
            },
        )

    async def _acquire_portal_page(
        self,
    ) -> tuple[Any, Callable[[], Awaitable[None]] | None]:
        if self._portal_page_factory is not None:
            return await self._portal_page_factory()

        from playwright.async_api import async_playwright

        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        async def cleanup() -> None:
            await context.close()
            await browser.close()
            await playwright.stop()

        timeout_ms = int(self._timeout_seconds * 1_000)
        try:
            await page.goto(
                self._source_url,
                wait_until="domcontentloaded",
                timeout=timeout_ms,
            )
        except Exception as error:
            if _is_timeout_error(error):
                raise build_portal_timeout_error() from error
            raise build_unavailable_error() from error
        await page.wait_for_timeout(2_000)
        return page, cleanup

    async def _assess_portal(self, page: Any, frame: Any) -> CaptchaPortalAssessment:
        iframe_urls = _collect_child_frame_urls(page)
        body_text_sample = await _extract_body_text_sample(frame)
        form_fields = await _collect_form_field_metadata(frame)
        submit_blocked = await _submit_blocked_by_captcha(frame, body_text_sample)

        return assess_captcha_portal_state(
            iframe_urls=iframe_urls,
            body_text_sample=body_text_sample,
            form_fields=form_fields,
            submit_blocked_by_captcha=submit_blocked,
        )

    def _log_portal_assessment(
        self,
        assessment: CaptchaPortalAssessment,
        *,
        tipo_documento: str,
    ) -> None:
        log_event = (
            "adres_captcha_required"
            if assessment.captcha_required
            else "adres_portal_captcha_scan_finished"
        )
        log_level = logger.warning if assessment.captcha_required else logger.info
        log_level(
            log_event,
            extra={
                "event": log_event,
                "component": "adres_web_adapter",
                "safe_metadata": {
                    "source_host": _safe_host(self._source_url),
                    "tipo_documento": tipo_documento,
                    "captcha_detected": assessment.captcha_detected,
                    "captcha_required": assessment.captcha_required,
                    "consultation_form_available": assessment.consultation_form_available,
                    "detected_signals": list(assessment.detected_signals),
                    "required_signals": list(assessment.required_signals),
                },
            },
        )

    def _log_consultation_finished(
        self,
        parsed: ParsedAdresConsultation,
        *,
        tipo_documento: str,
    ) -> None:
        logger.info(
            "adres_web_consultation_finished",
            extra={
                "event": "adres_web_consultation_finished",
                "component": "adres_web_adapter",
                "safe_metadata": {
                    "source_host": _safe_host(self._source_url),
                    "tipo_documento": tipo_documento,
                    "eps_encontrada": parsed.eps_encontrada,
                    "estado_afiliacion": parsed.estado_afiliacion,
                    "regimen": parsed.regimen,
                    "sin_afiliacion": parsed.sin_afiliacion,
                    "fecha_consulta": (
                        parsed.fecha_consulta.isoformat() if parsed.fecha_consulta else None
                    ),
                },
            },
        )

    def _log_form_fill_failed(
        self,
        safe_metadata: dict[str, Any],
        *,
        tipo_documento: str,
    ) -> None:
        logger.warning(
            "adres_form_fill_failed",
            extra={
                "event": "adres_form_fill_failed",
                "component": "adres_web_adapter",
                "safe_metadata": {
                    "source_host": _safe_host(self._source_url),
                    "tipo_documento": tipo_documento,
                    **safe_metadata,
                },
            },
        )

    async def _resolve_verification_challenge(
        self,
        page: Any,
        assessment: CaptchaPortalAssessment,
        *,
        tipo_documento: str,
    ) -> None:
        if self._verification_handler is None:
            return
        await resolve_verification_challenge(
            self._verification_handler,
            page=page,
            assessment=assessment,
            source="adres",
            source_url=self._source_url,
            tipo_documento=tipo_documento,
        )


async def resolve_verification_challenge(
    handler: VerificationChallengeHandler,
    *,
    page: Any,
    assessment: CaptchaPortalAssessment,
    source: VerificationChallengeSource,
    source_url: str,
    tipo_documento: str | None = None,
) -> None:
    safe_metadata: dict[str, Any] = {
        "source_host": _safe_host(source_url),
        "captcha_detected": assessment.captcha_detected,
        "captcha_required": assessment.captcha_required,
        "detected_signals": list(assessment.detected_signals),
        "required_signals": list(assessment.required_signals),
    }
    if tipo_documento is not None:
        safe_metadata["tipo_documento"] = tipo_documento

    try:
        await handler.handle_challenge(
            VerificationChallengeContext(
                source=source,
                challenge_type="captcha",
                page=page,
                safe_metadata=safe_metadata,
            )
        )
    except VerificationChallengeError as error:
        if source == "adres":
            raise AdresProviderError(code=error.code, safe_detail=error.safe_detail) from error
        from app.core.errors import RethusProviderError

        raise RethusProviderError(code=error.code, safe_detail=error.safe_detail) from error


def _build_success_result(parsed: ParsedAdresConsultation) -> AdresResult:
    message = "Consulta ADRES finalizada"
    if parsed.sin_afiliacion:
        message = "Consulta ADRES: sin afiliación activa registrada"

    return AdresResult(
        status="success",
        eps_encontrada=parsed.eps_encontrada,
        estado_afiliacion=parsed.estado_afiliacion,
        regimen=parsed.regimen,
        fecha_consulta=parsed.fecha_consulta,
        message=message,
    )


def build_captcha_required_error() -> AdresProviderError:
    return AdresProviderError(
        code="ADRES_CAPTCHA_REQUIRED",
        safe_detail=CAPTCHA_REQUIRED_DETAIL,
    )


def build_access_blocked_error() -> AdresProviderError:
    return AdresProviderError(
        code="ADRES_PORTAL_ACCESS_BLOCKED",
        safe_detail=ACCESS_BLOCKED_DETAIL,
    )


def build_unsupported_result_error() -> AdresProviderError:
    return AdresProviderError(
        code="ADRES_UNSUPPORTED_RESULT_FORMAT",
        safe_detail=UNSUPPORTED_RESULT_DETAIL,
    )


def build_form_unavailable_error() -> AdresProviderError:
    return AdresProviderError(
        code="ADRES_UNAVAILABLE",
        safe_detail=FORM_UNAVAILABLE_DETAIL,
    )


def build_form_fill_failed_error() -> AdresProviderError:
    return AdresProviderError(
        code="ADRES_FORM_FILL_FAILED",
        safe_detail=FORM_FILL_FAILED_DETAIL,
    )


def build_form_submit_failed_error() -> AdresProviderError:
    return AdresProviderError(
        code="ADRES_FORM_SUBMIT_FAILED",
        safe_detail=FORM_SUBMIT_FAILED_DETAIL,
    )


def build_portal_timeout_error() -> AdresProviderError:
    return AdresProviderError(
        code="ADRES_PORTAL_TIMEOUT",
        safe_detail=PORTAL_TIMEOUT_DETAIL,
    )


def build_unavailable_error() -> AdresProviderError:
    return AdresProviderError(
        code="ADRES_UNAVAILABLE",
        safe_detail=FORM_UNAVAILABLE_DETAIL,
    )


def _build_capture_error(error: ConsultationCaptureError) -> AdresProviderError:
    if error.code == "ADRES_PORTAL_TIMEOUT":
        return build_portal_timeout_error()
    if error.code == "ADRES_UNSUPPORTED_RESULT_FORMAT":
        return build_unsupported_result_error()
    if error.code == "ADRES_FORM_SUBMIT_FAILED":
        return build_form_submit_failed_error()
    return build_unavailable_error()


def _collect_child_frame_urls(page: Any) -> list[str]:
    iframe_urls: list[str] = []
    for index, frame in enumerate(page.frames):
        if index == 0:
            continue
        frame_url = getattr(frame, "url", "") or ""
        if isinstance(frame_url, str) and frame_url:
            iframe_urls.append(frame_url)
    return iframe_urls


async def _extract_body_text_sample(target: Any) -> str:
    try:
        body_text = await target.locator("body").inner_text(timeout=5_000)
    except Exception:
        return ""
    return sanitize_body_text_sample(body_text)


async def _collect_form_field_metadata(target: Any) -> list[dict[str, str | None]]:
    fields: list[dict[str, str | None]] = []
    locators = target.locator("input, select, textarea")
    try:
        count = await locators.count()
    except TypeError:
        count = locators.count()

    for index in range(min(count, 50)):
        locator = locators.nth(index)
        fields.append(
            {
                "name": await _safe_attr(locator, "name"),
                "id": await _safe_attr(locator, "id"),
                "placeholder": await _safe_attr(locator, "placeholder"),
            }
        )
    return fields


async def _safe_attr(locator: Any, attribute: str) -> str | None:
    try:
        value = await locator.get_attribute(attribute)
    except TypeError:
        value = locator.get_attribute(attribute)
    except Exception:
        return None
    if value is None or not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


async def _submit_blocked_by_captcha(target: Any, body_text_sample: str) -> bool:
    if not body_text_sample:
        return False

    blocking_messages = (
        "debe completar el captcha",
        "complete el captcha",
        "captcha es obligatorio",
        "verifique que no es un robot",
    )
    normalized = body_text_sample.lower()
    if not any(message in normalized for message in blocking_messages):
        return False

    try:
        disabled_controls = target.locator(
            "button[disabled], input[type='submit'][disabled], input[type='button'][disabled]"
        )
        count = await disabled_controls.count()
    except TypeError:
        count = disabled_controls.count()
    except Exception:
        return True

    return count > 0


def _is_timeout_error(error: Exception) -> bool:
    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    except ImportError:
        return isinstance(error, TimeoutError)
    return isinstance(error, (TimeoutError, PlaywrightTimeoutError))


def _safe_host(source_url: str) -> str:
    from urllib.parse import urlparse

    return urlparse(source_url).hostname or "unknown-host"
