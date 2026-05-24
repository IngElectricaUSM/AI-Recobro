import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.eps.factory import get_eps_adapter
from app.adapters.eps.mock import MockSanitasEpsAdapter
from app.adapters.eps.playwright_base import (
    PORTAL_TIMEOUT,
    RPA_EXECUTION_FAILED,
    PlaywrightEpsSession,
    PlaywrightEpsSessionManager,
    build_credentials_invalid_error,
    map_exception_to_error_payload,
)
from app.core.config import Settings
from app.core.errors import BusinessRuleError
from app.domain.enums import EvidenceType, JobType
from app.domain.rpa_models import RpaContext
from app.schemas.requests import AutomationJobRequest

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        job_workspace_root=str(tmp_path / "jobs"),
        playwright_headless=True,
        rpa_default_timeout_seconds=45,
    )


def _rpa_context(tmp_path: Path) -> RpaContext:
    payload = json.loads((FIXTURES_DIR / "job_radicacion.request.json").read_text(encoding="utf-8"))
    request = AutomationJobRequest.model_validate(payload)
    workspace = tmp_path / "jobs" / request.incapacidad.uuid / request.job.uuid
    workspace.mkdir(parents=True, exist_ok=True)
    assert request.incapacidad is not None
    assert request.radicacion is not None
    return RpaContext(
        job_uuid=request.job.uuid,
        incapacidad_uuid=request.incapacidad.uuid,
        flow_type=request.job.type,
        empresa=request.empresa,
        trabajador=request.trabajador,
        incapacidad=request.incapacidad,
        medico=request.medico,
        radicacion=request.radicacion,
        adjuntos=request.adjuntos,
        workspace_path=str(workspace),
        attachment_paths=[],
    )


def _build_playwright_mocks() -> tuple[MagicMock, MagicMock, MagicMock, MagicMock, MagicMock]:
    page = AsyncMock()
    page.close = AsyncMock()
    page.screenshot = AsyncMock()
    page.set_default_timeout = MagicMock()

    context = AsyncMock()
    context.new_page = AsyncMock(return_value=page)
    context.close = AsyncMock()
    context.set_default_timeout = MagicMock()

    browser = AsyncMock()
    browser.new_context = AsyncMock(return_value=context)
    browser.close = AsyncMock()

    playwright = AsyncMock()
    playwright.chromium.launch = AsyncMock(return_value=browser)
    playwright.stop = AsyncMock()

    launcher = AsyncMock()
    launcher.start = AsyncMock(return_value=playwright)
    return launcher, playwright, browser, context, page


@pytest.mark.asyncio
async def test_open_isolated_session_creates_browser_context_page(tmp_path: Path):
    manager = PlaywrightEpsSessionManager(_settings(tmp_path))
    rpa_context = _rpa_context(tmp_path)
    launcher, playwright, browser, context, page = _build_playwright_mocks()

    with patch(
        "playwright.async_api.async_playwright",
        return_value=launcher,
    ):
        session = await manager.open_isolated_session(rpa_context)

    assert session.job_uuid == rpa_context.job_uuid
    assert session.incapacidad_uuid == rpa_context.incapacidad_uuid
    assert session.browser is browser
    assert session.context is context
    assert session.page is page
    assert session.default_timeout_ms == 45_000
    browser.new_context.assert_awaited_once()
    context.new_page.assert_awaited_once()
    page.set_default_timeout.assert_called_once_with(45_000)
    context.set_default_timeout.assert_called_once_with(45_000)


@pytest.mark.asyncio
async def test_close_session_on_success_closes_browser_context_page(tmp_path: Path):
    manager = PlaywrightEpsSessionManager(_settings(tmp_path))
    launcher, playwright, browser, context, page = _build_playwright_mocks()
    session = PlaywrightEpsSession(
        job_uuid="job-1",
        incapacidad_uuid="inc-1",
        workspace_path=tmp_path,
        default_timeout_ms=30_000,
        browser=browser,
        context=context,
        page=page,
        playwright=playwright,
    )

    await manager.close_session(session)

    page.close.assert_awaited_once()
    context.close.assert_awaited_once()
    browser.close.assert_awaited_once()
    playwright.stop.assert_awaited_once()
    assert session.closed is True
    assert session.page is None
    assert session.context is None
    assert session.browser is None
    assert session.playwright is None


@pytest.mark.asyncio
async def test_run_with_isolated_session_closes_on_error(tmp_path: Path):
    manager = PlaywrightEpsSessionManager(_settings(tmp_path))
    rpa_context = _rpa_context(tmp_path)
    launcher, playwright, browser, context, page = _build_playwright_mocks()

    async def failing_execute(_session: PlaywrightEpsSession) -> None:
        raise RuntimeError("portal step failed")

    with patch(
        "playwright.async_api.async_playwright",
        return_value=launcher,
    ):
        with pytest.raises(RuntimeError, match="portal step failed"):
            await manager.run_with_isolated_session(rpa_context, failing_execute)

    page.close.assert_awaited_once()
    context.close.assert_awaited_once()
    browser.close.assert_awaited_once()
    playwright.stop.assert_awaited_once()


@pytest.mark.asyncio
async def test_capture_final_screenshot_returns_evidence_ref(tmp_path: Path):
    manager = PlaywrightEpsSessionManager(_settings(tmp_path))
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _, _, _, _, page = _build_playwright_mocks()
    session = PlaywrightEpsSession(
        job_uuid="job-rpa-999",
        incapacidad_uuid="inc-456",
        workspace_path=workspace,
        default_timeout_ms=30_000,
        browser=AsyncMock(),
        context=AsyncMock(),
        page=page,
        playwright=AsyncMock(),
    )

    evidence = await manager.capture_final_screenshot(session)

    page.screenshot.assert_awaited_once_with(path=str(workspace / "final.png"), full_page=True)
    assert evidence.type == EvidenceType.SCREENSHOT_FINAL
    assert evidence.storage_key == "evidences/inc-456/job-rpa-999/final.png"
    assert evidence.mime_type == "image/png"


@pytest.mark.asyncio
async def test_capture_error_screenshot_returns_screenshot_error_type(tmp_path: Path):
    manager = PlaywrightEpsSessionManager(_settings(tmp_path))
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _, _, _, _, page = _build_playwright_mocks()
    session = PlaywrightEpsSession(
        job_uuid="job-rpa-999",
        incapacidad_uuid="inc-456",
        workspace_path=workspace,
        default_timeout_ms=30_000,
        browser=AsyncMock(),
        context=AsyncMock(),
        page=page,
        playwright=AsyncMock(),
    )

    evidence = await manager.capture_error_screenshot(session)

    page.screenshot.assert_awaited_once_with(path=str(workspace / "error.png"), full_page=True)
    assert evidence is not None
    assert evidence.type == EvidenceType.SCREENSHOT_ERROR
    assert evidence.storage_key == "evidences/inc-456/job-rpa-999/error.png"


@pytest.mark.asyncio
async def test_capture_error_screenshot_returns_none_when_session_closed(tmp_path: Path):
    manager = PlaywrightEpsSessionManager(_settings(tmp_path))
    session = PlaywrightEpsSession(
        job_uuid="job-rpa-999",
        incapacidad_uuid="inc-456",
        workspace_path=tmp_path,
        default_timeout_ms=30_000,
        browser=None,
        context=None,
        page=None,
        playwright=None,
    )
    session.mark_closed()

    evidence = await manager.capture_error_screenshot(session)

    assert evidence is None


def test_timeout_maps_to_portal_timeout_controlled_error():
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError

    error = map_exception_to_error_payload(PlaywrightTimeoutError("navigation timeout"))

    assert error.code == PORTAL_TIMEOUT
    assert error.retryable is True
    assert error.user_action_required is False


def test_credentials_invalid_maps_to_controlled_error():
    error = map_exception_to_error_payload(build_credentials_invalid_error())

    assert error.code == "EPS_CREDENTIALS_INVALID"
    assert error.user_action_required is True
    assert error.retryable is False


def test_portal_unavailable_maps_to_controlled_error():
    from playwright.async_api import Error as PlaywrightError

    error = map_exception_to_error_payload(PlaywrightError("net::ERR_CONNECTION_REFUSED"))

    assert error.code == "EPS_PORTAL_UNAVAILABLE"
    assert error.retryable is True


def test_general_failure_maps_to_rpa_execution_failed():
    error = map_exception_to_error_payload(RuntimeError("unexpected selector state"))

    assert error.code == RPA_EXECUTION_FAILED
    assert error.user_action_required is True


@pytest.mark.asyncio
async def test_logs_do_not_contain_credentials(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
):
    manager = PlaywrightEpsSessionManager(_settings(tmp_path))
    rpa_context = _rpa_context(tmp_path)
    launcher, _, _, _, _ = _build_playwright_mocks()
    secret_password = "super-secret-eps-password-123"

    caplog.set_level(logging.INFO)

    with patch(
        "playwright.async_api.async_playwright",
        return_value=launcher,
    ):
        await manager.open_isolated_session(rpa_context)

    serialized_logs = caplog.text
    assert secret_password not in serialized_logs
    assert "cookie" not in serialized_logs.lower()
    assert "base64" not in serialized_logs.lower()


@pytest.mark.asyncio
async def test_existing_mock_eps_adapters_still_work(tmp_path: Path):
    adapter = get_eps_adapter("sanitas", JobType.EPS_RADICACION)
    assert isinstance(adapter, MockSanitasEpsAdapter)

    payload = json.loads((FIXTURES_DIR / "job_radicacion.request.json").read_text(encoding="utf-8"))
    request = AutomationJobRequest.model_validate(payload)
    assert request.incapacidad is not None
    assert request.radicacion is not None

    workspace = tmp_path / "mock-workspace"
    workspace.mkdir()

    context = RpaContext(
        job_uuid=request.job.uuid,
        incapacidad_uuid=request.incapacidad.uuid,
        flow_type=JobType.EPS_RADICACION,
        empresa=request.empresa,
        trabajador=request.trabajador,
        incapacidad=request.incapacidad,
        medico=request.medico,
        radicacion=request.radicacion,
        adjuntos=request.adjuntos,
        workspace_path=str(workspace),
        attachment_paths=[],
    )

    await adapter.validate_preconditions(context)
    result = await adapter.run(context)

    assert result.status == "success"
    assert result.numero_radicado == "RAD-123456"
