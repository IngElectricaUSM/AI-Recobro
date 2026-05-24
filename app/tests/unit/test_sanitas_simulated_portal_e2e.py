import json
import logging
from pathlib import Path

import pytest

from app.adapters.eps.credential_resolver import (
    EpsPortalCredentials,
    EnvironmentEpsCredentialResolver,
    MappingEpsCredentialResolver,
)
from app.adapters.eps.sanitas import SANITAS_SELECTORS, SanitasAdapter
from app.core.config import Settings
from app.domain.enums import EvidenceType, JobType
from app.domain.rpa_models import RpaContext
from app.schemas.requests import AutomationJobRequest
from app.workers.rpa_pipeline_helpers import build_radicacion_result, collect_evidences

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
SIMULATED_PORTAL_URL = (FIXTURES_DIR / "sanitas_portal_simulation.html").as_uri()


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        job_workspace_root=str(tmp_path / "jobs"),
        playwright_headless=True,
        rpa_default_timeout_seconds=30,
    )


def _credentials_resolver() -> MappingEpsCredentialResolver:
    return MappingEpsCredentialResolver(
        {
            "cred-999": EpsPortalCredentials(username="valid-user", password="valid-pass"),
            "cred-invalid": EpsPortalCredentials(username="bad-user", password="bad-pass"),
        }
    )


def _build_context(
    tmp_path: Path,
    *,
    attachment_paths: list[str],
    credencial_ref: str = "cred-999",
    portal_url: str = SIMULATED_PORTAL_URL,
) -> RpaContext:
    payload = json.loads((FIXTURES_DIR / "job_radicacion.request.json").read_text(encoding="utf-8"))
    request = AutomationJobRequest.model_validate(payload)
    workspace = tmp_path / "jobs" / request.incapacidad.uuid / request.job.uuid
    workspace.mkdir(parents=True, exist_ok=True)
    assert request.incapacidad is not None
    assert request.radicacion is not None

    return RpaContext(
        job_uuid=request.job.uuid,
        incapacidad_uuid=request.incapacidad.uuid,
        flow_type=JobType.EPS_RADICACION,
        empresa=request.empresa,
        trabajador=request.trabajador,
        incapacidad=request.incapacidad,
        medico=request.medico,
        radicacion=request.radicacion.model_copy(
            update={
                "portal_url": portal_url,
                "credencial_ref": credencial_ref,
            }
        ),
        adjuntos=request.adjuntos,
        workspace_path=str(workspace),
        attachment_paths=attachment_paths,
    )


def _write_attachments(tmp_path: Path, count: int = 1) -> list[str]:
    paths: list[str] = []
    for index in range(count):
        attachment = tmp_path / f"adjunto-{index + 1}.pdf"
        attachment.write_bytes(b"%PDF-1.4 simulated attachment")
        paths.append(str(attachment))
    return paths


@pytest.fixture
def sanitas_adapter(tmp_path: Path) -> SanitasAdapter:
    return SanitasAdapter(
        settings=_settings(tmp_path),
        credential_resolver=_credentials_resolver(),
    )


@pytest.mark.asyncio
async def test_simulated_portal_login_success(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(tmp_path, attachment_paths=attachment_paths)

    result = await sanitas_adapter.run(context)

    assert result.status == "success"


@pytest.mark.asyncio
async def test_simulated_portal_invalid_credentials_return_error_with_screenshot(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(
        tmp_path,
        attachment_paths=attachment_paths,
        credencial_ref="cred-invalid",
    )

    result = await sanitas_adapter.run(context)

    assert result.status == "error"
    assert result.error is not None
    assert result.error.code == "EPS_CREDENTIALS_INVALID"
    assert result.screenshot_final is not None
    assert result.screenshot_final.type == EvidenceType.SCREENSHOT_ERROR
    assert (Path(context.workspace_path) / "error.png").exists()


@pytest.mark.asyncio
async def test_simulated_portal_uploads_attachments(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    attachment_paths = _write_attachments(tmp_path, count=2)
    context = _build_context(tmp_path, attachment_paths=attachment_paths)

    result = await sanitas_adapter.run(context)

    assert result.status == "success"
    assert len(context.attachment_paths) == 2


@pytest.mark.asyncio
async def test_simulated_portal_reads_numero_radicado(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(tmp_path, attachment_paths=attachment_paths)

    result = await sanitas_adapter.run(context)

    assert result.numero_radicado == "RAD-SANITAS-789"


@pytest.mark.asyncio
async def test_simulated_portal_captures_final_screenshot(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(tmp_path, attachment_paths=attachment_paths)

    result = await sanitas_adapter.run(context)

    assert result.screenshot_final is not None
    assert result.screenshot_final.type == EvidenceType.SCREENSHOT_FINAL
    assert result.screenshot_final.storage_key == "evidences/inc-456/job-rpa-999/final.png"
    assert (Path(context.workspace_path) / "final.png").exists()
    assert (Path(context.workspace_path) / "final.png").stat().st_size > 0


@pytest.mark.asyncio
async def test_simulated_portal_rpa_result_and_callback_mapping(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(tmp_path, attachment_paths=attachment_paths)

    result = await sanitas_adapter.run(context)
    radicacion = build_radicacion_result(result)
    evidences = collect_evidences(result)

    assert result.eps == "SANITAS"
    assert result.flow_type == "eps_radicacion"
    assert result.status == "success"
    assert radicacion.estado_sugerido == "radicada"
    assert radicacion.numero_radicado == "RAD-SANITAS-789"
    assert len(evidences) == 1


@pytest.mark.asyncio
async def test_simulated_portal_resolves_credentials_from_environment(
    require_chromium: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("EPS_CREDENTIAL_CRED_999_USERNAME", "valid-user")
    monkeypatch.setenv("EPS_CREDENTIAL_CRED_999_PASSWORD", "valid-pass")

    adapter = SanitasAdapter(
        settings=_settings(tmp_path),
        credential_resolver=EnvironmentEpsCredentialResolver(),
    )
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(tmp_path, attachment_paths=attachment_paths)

    result = await adapter.run(context)

    assert result.status == "success"
    assert result.numero_radicado == "RAD-SANITAS-789"


@pytest.mark.asyncio
async def test_simulated_portal_does_not_log_credentials(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(tmp_path, attachment_paths=attachment_paths)

    caplog.set_level(logging.INFO)
    await sanitas_adapter.run(context)

    assert "valid-user" not in caplog.text
    assert "valid-pass" not in caplog.text


@pytest.mark.asyncio
async def test_simulated_portal_dom_reflects_radicacion_status(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    from app.adapters.eps.playwright_base import PlaywrightEpsSessionManager

    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(tmp_path, attachment_paths=attachment_paths)
    session_manager = PlaywrightEpsSessionManager(_settings(tmp_path))
    session = await session_manager.open_isolated_session(context)

    try:
        credentials = _credentials_resolver().resolve("cred-999", empresa_id=context.empresa.id)
        await sanitas_adapter._login(session, context, credentials)
        await sanitas_adapter._submit_radicacion(session, context)

        status = await session.page.locator(SANITAS_SELECTORS["radicacion_status"]).text_content()
        assert (status or "").strip() == "radicada"
    finally:
        await session_manager.close_session(session)


ANTIBOT_PORTAL_URL = (FIXTURES_DIR / "sanitas_portal_antibot_simulation.html").as_uri()


@pytest.mark.asyncio
async def test_simulated_portal_detects_antibot_block(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(
        tmp_path,
        attachment_paths=attachment_paths,
        portal_url=ANTIBOT_PORTAL_URL,
    )

    result = await sanitas_adapter.run(context)

    assert result.status == "error"
    assert result.error is not None
    assert result.error.code == "EPS_PORTAL_ACCESS_BLOCKED"
    assert result.error.retryable is False
    assert result.error.user_action_required is True


@pytest.mark.asyncio
async def test_simulated_portal_antibot_captures_error_screenshot(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(
        tmp_path,
        attachment_paths=attachment_paths,
        portal_url=ANTIBOT_PORTAL_URL,
    )

    result = await sanitas_adapter.run(context)

    assert result.screenshot_final is not None
    assert result.screenshot_final.type == EvidenceType.SCREENSHOT_ERROR
    assert (Path(context.workspace_path) / "error.png").exists()
    assert (Path(context.workspace_path) / "error.png").stat().st_size > 0


@pytest.mark.asyncio
async def test_simulated_portal_antibot_does_not_log_credentials(
    require_chromium: None,
    sanitas_adapter: SanitasAdapter,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
):
    attachment_paths = _write_attachments(tmp_path)
    context = _build_context(
        tmp_path,
        attachment_paths=attachment_paths,
        portal_url=ANTIBOT_PORTAL_URL,
    )

    caplog.set_level(logging.INFO)
    await sanitas_adapter.run(context)

    assert "valid-user" not in caplog.text
    assert "valid-pass" not in caplog.text
