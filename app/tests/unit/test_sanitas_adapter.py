import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.eps.credential_resolver import (
    EpsPortalCredentials,
    MappingEpsCredentialResolver,
)
from app.adapters.eps.factory import get_eps_adapter
from app.adapters.eps.playwright_base import PlaywrightEpsSession, PlaywrightEpsSessionManager
from app.adapters.eps.sanitas import SANITAS_SELECTORS, SanitasAdapter
from app.core.config import Settings
from app.core.errors import BusinessRuleError
from app.domain.enums import EvidenceType, JobType
from app.domain.rpa_models import RpaContext
from app.schemas.callbacks import EvidenceRef
from app.schemas.requests import AutomationJobRequest

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        job_workspace_root=str(tmp_path / "jobs"),
        playwright_headless=True,
        rpa_default_timeout_seconds=30,
    )


def _build_context(
    tmp_path: Path,
    *,
    portal_url: str = "https://portal-sanitas.example.com/login",
    attachment_paths: list[str] | None = None,
    flow_type: JobType = JobType.EPS_RADICACION,
) -> RpaContext:
    payload = json.loads((FIXTURES_DIR / "job_radicacion.request.json").read_text(encoding="utf-8"))
    payload["job"]["type"] = flow_type.value
    request = AutomationJobRequest.model_validate(payload)
    workspace = tmp_path / "jobs" / request.incapacidad.uuid / request.job.uuid
    workspace.mkdir(parents=True, exist_ok=True)
    assert request.incapacidad is not None
    assert request.radicacion is not None

    paths = attachment_paths or []
    return RpaContext(
        job_uuid=request.job.uuid,
        incapacidad_uuid=request.incapacidad.uuid,
        flow_type=flow_type,
        empresa=request.empresa,
        trabajador=request.trabajador,
        incapacidad=request.incapacidad,
        medico=request.medico,
        radicacion=request.radicacion.model_copy(update={"portal_url": portal_url}),
        adjuntos=request.adjuntos,
        workspace_path=str(workspace),
        attachment_paths=paths,
    )


def _credentials_resolver() -> MappingEpsCredentialResolver:
    return MappingEpsCredentialResolver(
        {
            "cred-999": EpsPortalCredentials(username="valid-user", password="valid-pass"),
            "cred-invalid": EpsPortalCredentials(username="bad-user", password="bad-pass"),
        }
    )


def _evidence(evidence_type: EvidenceType, filename: str) -> EvidenceRef:
    from datetime import datetime, timezone

    return EvidenceRef(
        type=evidence_type,
        storage_key=f"evidences/inc-456/job-rpa-999/{filename}",
        mime_type="image/png",
        captured_at=datetime.now(timezone.utc),
    )


class TrackingSessionManager(PlaywrightEpsSessionManager):
    def __init__(self, settings: Settings, page: AsyncMock) -> None:
        super().__init__(settings)
        self.page = page
        self.opened_sessions = 0
        self.closed_sessions = 0

    async def open_isolated_session(self, rpa_context: RpaContext) -> PlaywrightEpsSession:
        self.opened_sessions += 1
        workspace_path = Path(rpa_context.workspace_path)
        workspace_path.mkdir(parents=True, exist_ok=True)
        return PlaywrightEpsSession(
            job_uuid=rpa_context.job_uuid,
            incapacidad_uuid=rpa_context.incapacidad_uuid,
            workspace_path=workspace_path,
            default_timeout_ms=self.default_timeout_ms,
            browser=AsyncMock(),
            context=AsyncMock(),
            page=self.page,
            playwright=AsyncMock(),
        )

    async def close_session(self, session: PlaywrightEpsSession | None) -> None:
        self.closed_sessions += 1
        if session is not None:
            session.mark_closed()

    async def capture_final_screenshot(self, session: PlaywrightEpsSession) -> EvidenceRef:
        return _evidence(EvidenceType.SCREENSHOT_FINAL, "final.png")

    async def capture_error_screenshot(
        self,
        session: PlaywrightEpsSession | None,
    ) -> EvidenceRef | None:
        return _evidence(EvidenceType.SCREENSHOT_ERROR, "error.png")


def _success_page() -> AsyncMock:
    login_error = AsyncMock()
    login_error.is_visible = AsyncMock(return_value=False)

    numero_radicado = AsyncMock()
    numero_radicado.wait_for = AsyncMock()
    numero_radicado.text_content = AsyncMock(return_value="RAD-SANITAS-789")

    upload_input = AsyncMock()
    upload_input.wait_for = AsyncMock()
    upload_input.set_input_files = AsyncMock()

    uploaded_count = AsyncMock()
    uploaded_count.wait_for = AsyncMock()
    uploaded_count.text_content = AsyncMock(return_value="1")

    body = AsyncMock()
    body.inner_text = AsyncMock(return_value="Portal Sanitas simulado")

    anti_bot_block = AsyncMock()
    anti_bot_block.count = AsyncMock(return_value=0)

    locators = {
        "[data-testid='sanitas-login-username']": AsyncMock(),
        "[data-testid='sanitas-login-password']": AsyncMock(),
        "[data-testid='sanitas-login-submit']": AsyncMock(),
        "[data-testid='sanitas-login-error']": login_error,
        SANITAS_SELECTORS["anti_bot_block"]: anti_bot_block,
        "[data-testid='sanitas-upload-input']": upload_input,
        "[data-testid='sanitas-uploaded-count']": uploaded_count,
        "[data-testid='sanitas-submit-radicacion']": AsyncMock(),
        "[data-testid='sanitas-numero-radicado']": numero_radicado,
    }

    page = AsyncMock()
    page.goto = AsyncMock()
    page.wait_for_function = AsyncMock()

    def _locator(selector: str):
        if selector == "body":
            return body
        return locators[selector]

    page.locator = MagicMock(side_effect=_locator)
    return page


def _invalid_credentials_page() -> AsyncMock:
    login_error = AsyncMock()
    login_error.is_visible = AsyncMock(return_value=True)

    upload_input = AsyncMock()
    upload_input.wait_for = AsyncMock(side_effect=TimeoutError("login failed"))

    body = AsyncMock()
    body.inner_text = AsyncMock(return_value="Credenciales inválidas")

    anti_bot_block = AsyncMock()
    anti_bot_block.count = AsyncMock(return_value=0)

    locators = {
        "[data-testid='sanitas-login-username']": AsyncMock(),
        "[data-testid='sanitas-login-password']": AsyncMock(),
        "[data-testid='sanitas-login-submit']": AsyncMock(),
        "[data-testid='sanitas-login-error']": login_error,
        SANITAS_SELECTORS["anti_bot_block"]: anti_bot_block,
        "[data-testid='sanitas-upload-input']": upload_input,
    }

    page = AsyncMock()
    page.goto = AsyncMock()

    def _locator(selector: str):
        if selector == "body":
            return body
        return locators[selector]

    page.locator = MagicMock(side_effect=_locator)
    return page


def _anti_bot_page() -> AsyncMock:
    anti_bot_block = AsyncMock()
    anti_bot_block.count = AsyncMock(return_value=1)
    anti_bot_block.first = anti_bot_block
    anti_bot_block.is_visible = AsyncMock(return_value=True)

    body = AsyncMock()
    body.inner_text = AsyncMock(
        return_value=(
            "Lo sentimos... pero su actividad en la web nos ha hecho creer que sea un bot."
        )
    )

    locators = {
        SANITAS_SELECTORS["anti_bot_block"]: anti_bot_block,
    }

    page = AsyncMock()
    page.goto = AsyncMock()

    def _locator(selector: str):
        if selector == "body":
            return body
        return locators.get(selector, AsyncMock())

    page.locator = MagicMock(side_effect=_locator)
    return page


@pytest.mark.asyncio
async def test_validate_preconditions_requires_adjuntos(tmp_path: Path):
    adapter = SanitasAdapter(settings=_settings(tmp_path))
    context = _build_context(tmp_path, attachment_paths=[str(tmp_path / "doc.pdf")])
    context = context.model_copy(update={"adjuntos": []})

    with pytest.raises(BusinessRuleError) as error_info:
        await adapter.validate_preconditions(context)

    assert error_info.value.code == "MISSING_REQUIRED_ATTACHMENT"


@pytest.mark.asyncio
async def test_validate_preconditions_requires_files_in_workspace(tmp_path: Path):
    adapter = SanitasAdapter(settings=_settings(tmp_path))
    missing_path = str(tmp_path / "missing.pdf")
    context = _build_context(tmp_path, attachment_paths=[missing_path])

    with pytest.raises(BusinessRuleError) as error_info:
        await adapter.validate_preconditions(context)

    assert error_info.value.code == "MISSING_REQUIRED_ATTACHMENT"


@pytest.mark.asyncio
async def test_validate_preconditions_rejects_unsupported_flow(tmp_path: Path):
    adapter = SanitasAdapter(settings=_settings(tmp_path))
    context = _build_context(
        tmp_path,
        attachment_paths=[str(tmp_path / "doc.pdf")],
        flow_type=JobType.SOLICITUD_TRANSCRIPCION,
    )

    with pytest.raises(BusinessRuleError) as error_info:
        await adapter.validate_preconditions(context)

    assert error_info.value.code == "EPS_FLOW_NOT_SUPPORTED"


@pytest.mark.asyncio
async def test_run_success_returns_rpa_result_with_screenshot(tmp_path: Path):
    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")
    page = _success_page()
    session_manager = TrackingSessionManager(_settings(tmp_path), page)
    adapter = SanitasAdapter(
        settings=_settings(tmp_path),
        session_manager=session_manager,
        credential_resolver=_credentials_resolver(),
    )
    context = _build_context(tmp_path, attachment_paths=[str(attachment)])

    result = await adapter.run(context)

    assert result.status == "success"
    assert result.eps == "SANITAS"
    assert result.flow_type == "eps_radicacion"
    assert result.numero_radicado == "RAD-SANITAS-789"
    assert result.screenshot_final is not None
    assert result.screenshot_final.type == EvidenceType.SCREENSHOT_FINAL
    assert session_manager.closed_sessions == 1


@pytest.mark.asyncio
async def test_run_invalid_credentials_returns_controlled_error_with_screenshot(tmp_path: Path):
    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")
    page = _invalid_credentials_page()
    session_manager = TrackingSessionManager(_settings(tmp_path), page)
    adapter = SanitasAdapter(
        settings=_settings(tmp_path),
        session_manager=session_manager,
        credential_resolver=_credentials_resolver(),
    )
    context = _build_context(tmp_path, attachment_paths=[str(attachment)])
    context = context.model_copy(
        update={
            "radicacion": context.radicacion.model_copy(update={"credencial_ref": "cred-invalid"}),
        }
    )

    result = await adapter.run(context)

    assert result.status == "error"
    assert result.error is not None
    assert result.error.code == "EPS_CREDENTIALS_INVALID"
    assert result.screenshot_final is not None
    assert result.screenshot_final.type == EvidenceType.SCREENSHOT_ERROR
    assert session_manager.closed_sessions == 1


@pytest.mark.asyncio
async def test_run_antibot_block_returns_controlled_error_with_screenshot(tmp_path: Path):
    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")
    page = _anti_bot_page()
    session_manager = TrackingSessionManager(_settings(tmp_path), page)
    adapter = SanitasAdapter(
        settings=_settings(tmp_path),
        session_manager=session_manager,
        credential_resolver=_credentials_resolver(),
    )
    context = _build_context(tmp_path, attachment_paths=[str(attachment)])

    result = await adapter.run(context)

    assert result.status == "error"
    assert result.error is not None
    assert result.error.code == "EPS_PORTAL_ACCESS_BLOCKED"
    assert result.error.retryable is False
    assert result.error.user_action_required is True
    assert result.screenshot_final is not None
    assert result.screenshot_final.type == EvidenceType.SCREENSHOT_ERROR
    assert session_manager.closed_sessions == 1


@pytest.mark.asyncio
async def test_run_timeout_maps_to_portal_timeout(tmp_path: Path):
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError

    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")
    page = AsyncMock()
    page.goto = AsyncMock(side_effect=PlaywrightTimeoutError("navigation timeout"))
    session_manager = TrackingSessionManager(_settings(tmp_path), page)
    adapter = SanitasAdapter(
        settings=_settings(tmp_path),
        session_manager=session_manager,
        credential_resolver=_credentials_resolver(),
    )
    context = _build_context(tmp_path, attachment_paths=[str(attachment)])

    result = await adapter.run(context)

    assert result.status == "error"
    assert result.error is not None
    assert result.error.code == "PORTAL_TIMEOUT"
    assert session_manager.closed_sessions == 1


@pytest.mark.asyncio
async def test_run_closes_session_on_error(tmp_path: Path):
    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")
    page = AsyncMock()
    page.goto = AsyncMock(side_effect=RuntimeError("unexpected"))
    session_manager = TrackingSessionManager(_settings(tmp_path), page)
    adapter = SanitasAdapter(
        settings=_settings(tmp_path),
        session_manager=session_manager,
        credential_resolver=_credentials_resolver(),
    )
    context = _build_context(tmp_path, attachment_paths=[str(attachment)])

    await adapter.run(context)

    assert session_manager.opened_sessions == 1
    assert session_manager.closed_sessions == 1


@pytest.mark.asyncio
async def test_logs_do_not_contain_credentials(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")
    page = _success_page()
    session_manager = TrackingSessionManager(_settings(tmp_path), page)
    adapter = SanitasAdapter(
        settings=_settings(tmp_path),
        session_manager=session_manager,
        credential_resolver=_credentials_resolver(),
    )
    context = _build_context(tmp_path, attachment_paths=[str(attachment)])
    secret_password = "valid-pass"

    caplog.set_level(logging.INFO)
    await adapter.run(context)

    assert secret_password not in caplog.text
    assert "valid-user" not in caplog.text


def test_factory_returns_real_sanitas_when_mock_disabled():
    adapter = get_eps_adapter("sanitas", JobType.EPS_RADICACION, allow_mock=False)

    assert isinstance(adapter, SanitasAdapter)


def test_factory_still_returns_mock_sanitas_when_mock_enabled():
    from app.adapters.eps.mock import MockSanitasEpsAdapter

    adapter = get_eps_adapter("sanitas", JobType.EPS_RADICACION, allow_mock=True)

    assert isinstance(adapter, MockSanitasEpsAdapter)


def test_factory_real_sanitas_does_not_support_transcripcion():
    with pytest.raises(BusinessRuleError) as error_info:
        get_eps_adapter("sanitas", JobType.SOLICITUD_TRANSCRIPCION, allow_mock=False)

    assert error_info.value.code == "EPS_FLOW_NOT_SUPPORTED"


@pytest.mark.asyncio
async def test_sanitas_radicacion_against_simulated_portal(
    require_chromium: None,
    tmp_path: Path,
):
    html_path = FIXTURES_DIR / "sanitas_portal_simulation.html"
    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")

    context = _build_context(
        tmp_path,
        portal_url=html_path.as_uri(),
        attachment_paths=[str(attachment)],
    )

    adapter = SanitasAdapter(
        settings=_settings(tmp_path),
        credential_resolver=_credentials_resolver(),
    )

    result = await adapter.run(context)

    assert result.status == "success"
    assert result.numero_radicado == "RAD-SANITAS-789"
    assert result.screenshot_final is not None
    assert (Path(context.workspace_path) / "final.png").exists()
