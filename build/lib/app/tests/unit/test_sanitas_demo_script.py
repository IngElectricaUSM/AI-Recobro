import importlib.util
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "run_sanitas_radicacion_demo.py"
FIXTURE_PATH = PROJECT_ROOT / "app" / "tests" / "fixtures" / "job_radicacion.request.json"


def _load_demo_module():
    spec = importlib.util.spec_from_file_location("run_sanitas_radicacion_demo", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_run_sanitas_radicacion_demo_script_exists():
    assert SCRIPT_PATH.exists()


def test_load_fixture_payload_reads_job_radicacion_fixture():
    demo = _load_demo_module()
    payload = demo.load_fixture_payload(FIXTURE_PATH)

    assert payload["job"]["type"] == "eps_radicacion"
    assert payload["radicacion"]["adapter_key"] == "sanitas"


@pytest.mark.asyncio
async def test_run_sanitas_radicacion_demo_executes_with_mocked_adapter(tmp_path: Path):
    demo = _load_demo_module()
    from app.core.config import Settings
    from app.domain.enums import EvidenceType, JobType
    from app.schemas.callbacks import EvidenceRef, RpaResult
    from datetime import datetime, timezone

    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")

    mock_adapter = MagicMock()
    mock_adapter.validate_preconditions = AsyncMock()
    mock_adapter.run = AsyncMock(
        return_value=RpaResult(
            eps="SANITAS",
            flow_type="eps_radicacion",
            status="success",
            numero_radicado="RAD-DEMO-001",
            screenshot_final=EvidenceRef(
                type=EvidenceType.SCREENSHOT_FINAL,
                storage_key="evidences/inc-456/job-rpa-999/final.png",
                mime_type="image/png",
                captured_at=datetime.now(timezone.utc),
            ),
        )
    )

    settings = Settings(
        job_workspace_root=str(tmp_path / "jobs"),
        eps_use_mock_adapters=False,
    )

    result = await demo.run_sanitas_radicacion_demo(
        fixture_path=FIXTURE_PATH,
        settings=settings,
        adapter=mock_adapter,
        attachment_paths_env=str(attachment),
    )

    assert result.status == "success"
    assert result.numero_radicado == "RAD-DEMO-001"
    assert result.error_code is None
    assert "password" not in json.dumps(result.to_dict()).lower()

    mock_adapter.validate_preconditions.assert_awaited_once()
    mock_adapter.run.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_sanitas_radicacion_demo_returns_safe_error_fields_on_failure(
    tmp_path: Path,
):
    demo = _load_demo_module()
    from app.core.config import Settings
    from app.domain.enums import EvidenceType, Severity
    from app.schemas.callbacks import ErrorPayload, EvidenceRef, RpaResult
    from datetime import datetime, timezone

    attachment = tmp_path / "incapacidad.pdf"
    attachment.write_bytes(b"%PDF-1.4")

    mock_adapter = MagicMock()
    mock_adapter.validate_preconditions = AsyncMock()
    mock_adapter.run = AsyncMock(
        return_value=RpaResult(
            eps="SANITAS",
            flow_type="eps_radicacion",
            status="error",
            screenshot_final=EvidenceRef(
                type=EvidenceType.SCREENSHOT_ERROR,
                storage_key="evidences/inc-456/job-rpa-999/error.png",
                mime_type="image/png",
                captured_at=datetime.now(timezone.utc),
            ),
            error=ErrorPayload(
                code="EPS_CREDENTIALS_INVALID",
                severity=Severity.BLOCKING,
                source="eps_adapter",
                retryable=False,
                user_action_required=True,
                safe_detail="Las credenciales EPS no son válidas para el portal",
            ),
        )
    )

    settings = Settings(
        job_workspace_root=str(tmp_path / "jobs"),
        eps_use_mock_adapters=False,
    )
    workspace = tmp_path / "jobs" / "inc-456" / "job-rpa-999"
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "error.png").write_bytes(b"png")

    result = await demo.run_sanitas_radicacion_demo(
        fixture_path=FIXTURE_PATH,
        settings=settings,
        adapter=mock_adapter,
        attachment_paths_env=str(attachment),
    )

    assert result.status == "error"
    assert result.error_code == "EPS_CREDENTIALS_INVALID"
    assert result.evidence_storage_key == "evidences/inc-456/job-rpa-999/error.png"
    assert result.evidence_path == str(workspace / "error.png")
