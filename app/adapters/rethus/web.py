"""Adapter web RETHUS — consulta real pendiente; soporta desafíos de verificación."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.adapters.adres.captcha_detection import CaptchaPortalAssessment, assess_captcha_portal_state
from app.adapters.adres.web import (
    _collect_child_frame_urls,
    _collect_form_field_metadata,
    _extract_body_text_sample,
    _safe_host,
    _submit_blocked_by_captcha,
    resolve_verification_challenge,
)
from app.adapters.verification.base import VerificationChallengeHandler
from app.core.config import Settings
from app.core.errors import RethusProviderError
from app.core.logging import get_logger
from app.schemas.callbacks import RethusResult

logger = get_logger("rethus_web_adapter")

NOT_IMPLEMENTED_DETAIL = "La consulta web RETHUS aún no está implementada"
CAPTCHA_REQUIRED_DETAIL = "La consulta RETHUS requiere captcha o validación humana"

PortalPageFactory = Callable[[], Awaitable[tuple[Any, Callable[[], Awaitable[None]] | None]]]


class RethusWebAdapter:
    """Adapter para consulta web oficial RETHUS (estructura base)."""

    def __init__(
        self,
        settings: Settings,
        *,
        source_url: str | None = None,
        portal_page_factory: PortalPageFactory | None = None,
        verification_challenge_handler: VerificationChallengeHandler | None = None,
    ) -> None:
        self._source_url = (source_url or "").strip()
        self._timeout_seconds = settings.rethus_timeout_seconds
        self._portal_page_factory = portal_page_factory
        self._verification_handler = verification_challenge_handler

    async def validate_doctor(
        self,
        medico_nombre: str | None,
        registro_medico: str | None,
    ) -> RethusResult:
        page, cleanup = await self._acquire_portal_page()
        try:
            assessment = await self._assess_portal(page)
            self._log_portal_assessment(assessment)

            if self._verification_handler is not None and assessment.captcha_required:
                await resolve_verification_challenge(
                    self._verification_handler,
                    page=page,
                    assessment=assessment,
                    source="rethus",
                    source_url=self._source_url or "unknown-source",
                )

            if assessment.captcha_required:
                raise build_captcha_required_error()

            raise build_not_implemented_error()
        finally:
            if cleanup is not None:
                await cleanup()

    async def _acquire_portal_page(
        self,
    ) -> tuple[Any, Callable[[], Awaitable[None]] | None]:
        if self._portal_page_factory is not None:
            return await self._portal_page_factory()

        if not self._source_url:
            raise build_not_implemented_error()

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
        await page.goto(
            self._source_url,
            wait_until="domcontentloaded",
            timeout=timeout_ms,
        )
        await page.wait_for_timeout(2_000)
        return page, cleanup

    async def _assess_portal(self, page: Any) -> CaptchaPortalAssessment:
        iframe_urls = _collect_child_frame_urls(page)
        body_text_sample = await _extract_body_text_sample(page)
        form_fields = await _collect_form_field_metadata(page)
        submit_blocked = await _submit_blocked_by_captcha(page, body_text_sample)

        return assess_captcha_portal_state(
            iframe_urls=iframe_urls,
            body_text_sample=body_text_sample,
            form_fields=form_fields,
            submit_blocked_by_captcha=submit_blocked,
        )

    def _log_portal_assessment(self, assessment: CaptchaPortalAssessment) -> None:
        logger.info(
            "rethus_portal_captcha_scan_finished",
            extra={
                "event": "rethus_portal_captcha_scan_finished",
                "component": "rethus_web_adapter",
                "safe_metadata": {
                    "source_host": _safe_host(self._source_url) if self._source_url else None,
                    "captcha_detected": assessment.captcha_detected,
                    "captcha_required": assessment.captcha_required,
                    "detected_signals": list(assessment.detected_signals),
                    "required_signals": list(assessment.required_signals),
                },
            },
        )


def build_captcha_required_error() -> RethusProviderError:
    return RethusProviderError(
        code="RETHUS_CAPTCHA_REQUIRED",
        safe_detail=CAPTCHA_REQUIRED_DETAIL,
    )


def build_not_implemented_error() -> RethusProviderError:
    return RethusProviderError(
        code="RETHUS_UNAVAILABLE",
        safe_detail=NOT_IMPLEMENTED_DETAIL,
    )
