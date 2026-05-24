from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

from app.core.config import Settings
from app.core.errors import BusinessRuleError
from app.core.logging import get_logger
from app.core.security import sanitize_url_for_log
from app.domain.enums import EvidenceType, Severity
from app.domain.rpa_models import RpaContext
from app.schemas.callbacks import ErrorPayload, EvidenceRef

logger = get_logger("playwright_eps_base")

RPA_EXECUTION_FAILED = "RPA_EXECUTION_FAILED"
PORTAL_TIMEOUT = "PORTAL_TIMEOUT"

T = TypeVar("T")


def build_evidence_storage_key(
    incapacidad_uuid: str,
    job_uuid: str,
    filename: str,
) -> str:
    return f"evidences/{incapacidad_uuid}/{job_uuid}/{filename}"


def build_credentials_invalid_error() -> BusinessRuleError:
    return BusinessRuleError(
        code="EPS_CREDENTIALS_INVALID",
        safe_detail="Las credenciales EPS no son válidas para el portal",
        http_status=422,
        retryable=False,
        user_action_required=True,
    )


def build_portal_access_blocked_error() -> BusinessRuleError:
    return BusinessRuleError(
        code="EPS_PORTAL_ACCESS_BLOCKED",
        safe_detail=(
            "El portal EPS bloqueó el acceso automatizado. "
            "Se requiere intervención manual para continuar."
        ),
        http_status=422,
        retryable=False,
        user_action_required=True,
    )


def map_exception_to_error_payload(
    exc: Exception,
    *,
    source: str = "eps_adapter",
) -> ErrorPayload:
    if isinstance(exc, BusinessRuleError):
        return ErrorPayload(
            code=exc.code,
            severity=Severity.BLOCKING,
            source=source,
            retryable=exc.retryable,
            user_action_required=exc.user_action_required,
            safe_detail=exc.safe_detail,
        )

    timeout_error = _try_import_playwright_timeout_error()
    if timeout_error is not None and isinstance(exc, timeout_error):
        return ErrorPayload(
            code=PORTAL_TIMEOUT,
            severity=Severity.BLOCKING,
            source=source,
            retryable=True,
            user_action_required=False,
            safe_detail="El portal EPS no respondió dentro del tiempo esperado",
        )

    playwright_error = _try_import_playwright_error()
    if playwright_error is not None and isinstance(exc, playwright_error):
        return ErrorPayload(
            code="EPS_PORTAL_UNAVAILABLE",
            severity=Severity.BLOCKING,
            source=source,
            retryable=True,
            user_action_required=False,
            safe_detail="El portal EPS no está disponible en este momento",
        )

    return ErrorPayload(
        code=RPA_EXECUTION_FAILED,
        severity=Severity.BLOCKING,
        source=source,
        retryable=False,
        user_action_required=True,
        safe_detail="La automatización RPA falló durante la ejecución",
    )


def _try_import_playwright_timeout_error() -> type[BaseException] | None:
    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    except ImportError:
        return None
    return PlaywrightTimeoutError


def _try_import_playwright_error() -> type[BaseException] | None:
    try:
        from playwright.async_api import Error as PlaywrightError
    except ImportError:
        return None
    return PlaywrightError


@dataclass
class PlaywrightEpsSession:
    job_uuid: str
    incapacidad_uuid: str
    workspace_path: Path
    default_timeout_ms: int
    browser: Any
    context: Any
    page: Any
    playwright: Any
    closed: bool = field(default=False, init=False)

    def mark_closed(self) -> None:
        self.closed = True


class PlaywrightEpsSessionManager:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def default_timeout_ms(self) -> int:
        return self._settings.rpa_default_timeout_seconds * 1000

    async def open_isolated_session(self, rpa_context: RpaContext) -> PlaywrightEpsSession:
        from playwright.async_api import async_playwright

        workspace_path = Path(rpa_context.workspace_path)
        workspace_path.mkdir(parents=True, exist_ok=True)

        logger.info(
            "playwright_session_opening",
            extra={
                "event": "playwright_session_opening",
                "job_uuid": rpa_context.job_uuid,
                "incapacidad_uuid": rpa_context.incapacidad_uuid,
                "component": "playwright_eps_base",
                "safe_metadata": {
                    "eps_code": rpa_context.radicacion.eps_code,
                    "adapter_key": rpa_context.radicacion.adapter_key,
                    "portal_url": sanitize_url_for_log(str(rpa_context.radicacion.portal_url)),
                },
            },
        )

        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(headless=self._settings.playwright_headless)
        context = await browser.new_context()
        page = await context.new_page()
        page.set_default_timeout(self.default_timeout_ms)
        context.set_default_timeout(self.default_timeout_ms)

        logger.info(
            "playwright_session_opened",
            extra={
                "event": "playwright_session_opened",
                "job_uuid": rpa_context.job_uuid,
                "incapacidad_uuid": rpa_context.incapacidad_uuid,
                "component": "playwright_eps_base",
                "safe_metadata": {
                    "timeout_ms": self.default_timeout_ms,
                    "headless": self._settings.playwright_headless,
                },
            },
        )

        return PlaywrightEpsSession(
            job_uuid=rpa_context.job_uuid,
            incapacidad_uuid=rpa_context.incapacidad_uuid,
            workspace_path=workspace_path,
            default_timeout_ms=self.default_timeout_ms,
            browser=browser,
            context=context,
            page=page,
            playwright=playwright,
        )

    async def close_session(self, session: PlaywrightEpsSession | None) -> None:
        if session is None or session.closed:
            return

        await self._close_target("page", session.page, lambda target: target.close())
        session.page = None
        await self._close_target("context", session.context, lambda target: target.close())
        session.context = None
        await self._close_target("browser", session.browser, lambda target: target.close())
        session.browser = None
        await self._close_target("playwright", session.playwright, lambda target: target.stop())
        session.playwright = None
        session.mark_closed()

        logger.info(
            "playwright_session_closed",
            extra={
                "event": "playwright_session_closed",
                "job_uuid": session.job_uuid,
                "incapacidad_uuid": session.incapacidad_uuid,
                "component": "playwright_eps_base",
            },
        )

    async def run_with_isolated_session(
        self,
        rpa_context: RpaContext,
        execute: Callable[[PlaywrightEpsSession], Awaitable[T]],
    ) -> T:
        session: PlaywrightEpsSession | None = None
        try:
            session = await self.open_isolated_session(rpa_context)
            return await execute(session)
        finally:
            await self.close_session(session)

    async def capture_screenshot(
        self,
        session: PlaywrightEpsSession,
        *,
        evidence_type: EvidenceType,
        filename: str,
    ) -> EvidenceRef:
        destination = session.workspace_path / filename
        await session.page.screenshot(path=str(destination), full_page=True)

        return EvidenceRef(
            type=evidence_type,
            storage_key=build_evidence_storage_key(
                session.incapacidad_uuid,
                session.job_uuid,
                filename,
            ),
            mime_type="image/png",
            captured_at=datetime.now(timezone.utc),
        )

    async def capture_final_screenshot(self, session: PlaywrightEpsSession) -> EvidenceRef:
        return await self.capture_screenshot(
            session,
            evidence_type=EvidenceType.SCREENSHOT_FINAL,
            filename="final.png",
        )

    async def capture_error_screenshot(
        self,
        session: PlaywrightEpsSession | None,
    ) -> EvidenceRef | None:
        if session is None or session.page is None or session.closed:
            return None

        try:
            return await self.capture_screenshot(
                session,
                evidence_type=EvidenceType.SCREENSHOT_ERROR,
                filename="error.png",
            )
        except Exception:
            logger.warning(
                "playwright_error_screenshot_failed",
                extra={
                    "event": "playwright_error_screenshot_failed",
                    "job_uuid": session.job_uuid,
                    "incapacidad_uuid": session.incapacidad_uuid,
                    "component": "playwright_eps_base",
                },
            )
            return None

    async def _close_target(
        self,
        label: str,
        target: Any,
        closer: Callable[[Any], Awaitable[None]],
    ) -> None:
        if target is None:
            return

        try:
            await closer(target)
        except Exception as error:
            logger.warning(
                "playwright_session_close_failed",
                extra={
                    "event": "playwright_session_close_failed",
                    "component": "playwright_eps_base",
                    "safe_metadata": {
                        "target": label,
                        "reason": type(error).__name__,
                    },
                },
            )
