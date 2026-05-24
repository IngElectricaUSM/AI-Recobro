from __future__ import annotations

from pathlib import Path
from typing import Literal

from app.adapters.eps.credential_resolver import (
    EpsCredentialResolver,
    EnvironmentEpsCredentialResolver,
    EpsPortalCredentials,
)
from app.adapters.eps.playwright_base import (
    PlaywrightEpsSession,
    PlaywrightEpsSessionManager,
    build_credentials_invalid_error,
    build_portal_access_blocked_error,
    map_exception_to_error_payload,
)
from app.core.config import Settings, get_settings
from app.core.errors import BusinessRuleError
from app.core.logging import get_logger
from app.domain.enums import JobType
from app.domain.rpa_models import RpaContext
from app.schemas.callbacks import ErrorPayload, EvidenceRef, RpaResult

logger = get_logger("sanitas_eps_adapter")

SANITAS_SELECTORS = {
    "login_username": "[data-testid='sanitas-login-username']",
    "login_password": "[data-testid='sanitas-login-password']",
    "login_submit": "[data-testid='sanitas-login-submit']",
    "login_error": "[data-testid='sanitas-login-error']",
    "anti_bot_block": "[data-testid='sanitas-anti-bot-blocked']",
    "upload_input": "[data-testid='sanitas-upload-input']",
    "uploaded_count": "[data-testid='sanitas-uploaded-count']",
    "submit_radicacion": "[data-testid='sanitas-submit-radicacion']",
    "numero_radicado": "[data-testid='sanitas-numero-radicado']",
    "radicacion_status": "[data-testid='sanitas-radicacion-status']",
}

SANITAS_ANTI_BOT_TEXT_MARKERS = (
    "nos ha hecho creer que sea un bot",
)


def _flow_type_value(flow_type: JobType) -> Literal["eps_radicacion", "solicitud_transcripcion"]:
    if flow_type == JobType.SOLICITUD_TRANSCRIPCION:
        return "solicitud_transcripcion"
    return "eps_radicacion"


class SanitasAdapter:
    eps_code = "SANITAS"
    adapter_key = "sanitas"
    supported_flows = {JobType.EPS_RADICACION}

    def __init__(
        self,
        settings: Settings | None = None,
        session_manager: PlaywrightEpsSessionManager | None = None,
        credential_resolver: EpsCredentialResolver | None = None,
    ) -> None:
        resolved_settings = settings or get_settings()
        self._settings = resolved_settings
        self._session_manager = session_manager or PlaywrightEpsSessionManager(resolved_settings)
        self._credential_resolver = credential_resolver or EnvironmentEpsCredentialResolver()

    async def validate_preconditions(self, context: RpaContext) -> None:
        if context.flow_type not in self.supported_flows:
            raise BusinessRuleError(
                code="EPS_FLOW_NOT_SUPPORTED",
                safe_detail="El adaptador Sanitas no soporta el flujo solicitado",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if not context.adjuntos:
            raise BusinessRuleError(
                code="MISSING_REQUIRED_ATTACHMENT",
                safe_detail="Faltan adjuntos requeridos para la EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if not context.attachment_paths:
            raise BusinessRuleError(
                code="MISSING_REQUIRED_ATTACHMENT",
                safe_detail="Los adjuntos no están disponibles en el workspace del job",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        for attachment_path in context.attachment_paths:
            if not Path(attachment_path).exists():
                raise BusinessRuleError(
                    code="MISSING_REQUIRED_ATTACHMENT",
                    safe_detail="Un adjunto requerido no está disponible en el workspace del job",
                    http_status=422,
                    retryable=False,
                    user_action_required=True,
                )

        if not context.radicacion.credencial_ref.strip():
            raise BusinessRuleError(
                code="MISSING_CREDENTIAL_REF",
                safe_detail="El job RPA requiere una referencia de credencial EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

    async def run(self, context: RpaContext) -> RpaResult:
        session: PlaywrightEpsSession | None = None
        flow_type = _flow_type_value(context.flow_type)

        try:
            session = await self._session_manager.open_isolated_session(context)
            return await self._execute_radicacion(session, context, flow_type=flow_type)
        except BusinessRuleError as error:
            error_screenshot = await self._session_manager.capture_error_screenshot(session)
            return self._build_error_result(
                context,
                flow_type=flow_type,
                error=map_exception_to_error_payload(error),
                screenshot=error_screenshot,
            )
        except Exception as error:
            error_screenshot = await self._session_manager.capture_error_screenshot(session)
            return self._build_error_result(
                context,
                flow_type=flow_type,
                error=map_exception_to_error_payload(error),
                screenshot=error_screenshot,
            )
        finally:
            await self._session_manager.close_session(session)

    async def _execute_radicacion(
        self,
        session: PlaywrightEpsSession,
        context: RpaContext,
        *,
        flow_type: Literal["eps_radicacion", "solicitud_transcripcion"],
    ) -> RpaResult:
        credentials = self._credential_resolver.resolve(
            context.radicacion.credencial_ref,
            empresa_id=context.empresa.id,
        )

        logger.info(
            "sanitas_radicacion_started",
            extra={
                "event": "sanitas_radicacion_started",
                "job_uuid": context.job_uuid,
                "incapacidad_uuid": context.incapacidad_uuid,
                "component": "sanitas_eps_adapter",
                "safe_metadata": {
                    "eps_code": self.eps_code,
                    "attachments_count": len(context.attachment_paths),
                },
            },
        )

        await self._login(session, context, credentials)
        numero_radicado = await self._submit_radicacion(session, context)
        screenshot = await self._session_manager.capture_final_screenshot(session)

        logger.info(
            "sanitas_radicacion_finished",
            extra={
                "event": "sanitas_radicacion_finished",
                "job_uuid": context.job_uuid,
                "incapacidad_uuid": context.incapacidad_uuid,
                "component": "sanitas_eps_adapter",
                "safe_metadata": {
                    "status": "success",
                    "numero_radicado_present": bool(numero_radicado),
                },
            },
        )

        return RpaResult(
            eps=self.eps_code,
            flow_type=flow_type,
            status="success",
            numero_radicado=numero_radicado,
            screenshot_final=screenshot,
        )

    async def _login(
        self,
        session: PlaywrightEpsSession,
        context: RpaContext,
        credentials: EpsPortalCredentials,
    ) -> None:
        page = session.page
        await page.goto(str(context.radicacion.portal_url), wait_until="domcontentloaded")
        await self._raise_if_portal_access_blocked(session, context)

        await page.locator(SANITAS_SELECTORS["login_username"]).fill(credentials.username)
        await page.locator(SANITAS_SELECTORS["login_password"]).fill(credentials.password)
        await page.locator(SANITAS_SELECTORS["login_submit"]).click()

        upload_input = page.locator(SANITAS_SELECTORS["upload_input"])
        login_error = page.locator(SANITAS_SELECTORS["login_error"])

        try:
            await upload_input.wait_for(state="visible", timeout=session.default_timeout_ms)
        except Exception:
            await self._raise_if_portal_access_blocked(session, context)
            if await login_error.is_visible():
                raise build_credentials_invalid_error() from None
            raise

    async def _raise_if_portal_access_blocked(
        self,
        session: PlaywrightEpsSession,
        context: RpaContext,
    ) -> None:
        page = session.page
        anti_bot_block = page.locator(SANITAS_SELECTORS["anti_bot_block"])
        if await anti_bot_block.count() > 0 and await anti_bot_block.first.is_visible():
            logger.warning(
                "sanitas_portal_access_blocked",
                extra={
                    "event": "sanitas_portal_access_blocked",
                    "job_uuid": context.job_uuid,
                    "incapacidad_uuid": context.incapacidad_uuid,
                    "component": "sanitas_eps_adapter",
                    "safe_metadata": {"detection": "anti_bot_marker"},
                },
            )
            raise build_portal_access_blocked_error()

        body_text = await page.locator("body").inner_text()
        normalized_body = body_text.lower()
        for marker in SANITAS_ANTI_BOT_TEXT_MARKERS:
            if marker in normalized_body:
                logger.warning(
                    "sanitas_portal_access_blocked",
                    extra={
                        "event": "sanitas_portal_access_blocked",
                        "job_uuid": context.job_uuid,
                        "incapacidad_uuid": context.incapacidad_uuid,
                        "component": "sanitas_eps_adapter",
                        "safe_metadata": {"detection": "anti_bot_text"},
                    },
                )
                raise build_portal_access_blocked_error()

    async def _submit_radicacion(self, session: PlaywrightEpsSession, context: RpaContext) -> str:
        page = session.page
        upload_input = page.locator(SANITAS_SELECTORS["upload_input"])

        if len(context.attachment_paths) == 1:
            await upload_input.set_input_files(context.attachment_paths[0])
        else:
            await upload_input.set_input_files(context.attachment_paths)

        uploaded_count = page.locator(SANITAS_SELECTORS["uploaded_count"])
        await uploaded_count.wait_for(state="visible")
        expected_count = str(len(context.attachment_paths))
        await page.wait_for_function(
            "(expected) => document.querySelector('[data-testid=\"sanitas-uploaded-count\"]')"
            "?.textContent === expected",
            arg=expected_count,
            timeout=session.default_timeout_ms,
        )

        await page.locator(SANITAS_SELECTORS["submit_radicacion"]).click()

        numero_locator = page.locator(SANITAS_SELECTORS["numero_radicado"])
        await numero_locator.wait_for(state="visible")
        await page.wait_for_function(
            "() => {"
            "const value = document.querySelector('[data-testid=\"sanitas-numero-radicado\"]')"
            "?.textContent?.trim();"
            "return Boolean(value);"
            "}",
            timeout=session.default_timeout_ms,
        )
        numero_radicado = (await numero_locator.text_content() or "").strip()
        if not numero_radicado:
            raise BusinessRuleError(
                code="RPA_EXECUTION_FAILED",
                safe_detail="El portal Sanitas no entregó un número de radicado",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )
        return numero_radicado

    @staticmethod
    def _build_error_result(
        context: RpaContext,
        *,
        flow_type: Literal["eps_radicacion", "solicitud_transcripcion"],
        error: ErrorPayload,
        screenshot: EvidenceRef | None,
    ) -> RpaResult:
        return RpaResult(
            eps="SANITAS",
            flow_type=flow_type,
            status="error",
            screenshot_final=screenshot,
            error=error,
        )
