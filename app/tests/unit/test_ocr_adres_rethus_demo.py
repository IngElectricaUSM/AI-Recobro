import importlib.util
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
DEMO_FIXTURE = PROJECT_ROOT / "app" / "tests" / "fixtures" / "job_ocr_adres_rethus.demo.json"


def _load_script_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_demo_scripts_exist():
    assert (SCRIPTS_DIR / "mock_callback_receiver.py").exists()
    assert (SCRIPTS_DIR / "serve_demo_pdf.py").exists()
    assert (SCRIPTS_DIR / "run_ocr_adres_rethus_demo.py").exists()
    assert DEMO_FIXTURE.exists()
    assert (PROJECT_ROOT / "app" / "tests" / "fixtures" / "demo" / "incapacidad_demo.pdf").exists()


def test_build_demo_payload_points_to_local_services():
    demo = _load_script_module(
        "run_ocr_adres_rethus_demo",
        SCRIPTS_DIR / "run_ocr_adres_rethus_demo.py",
    )

    payload = demo.build_demo_payload()

    assert payload["job"]["type"] == "ocr_adres_rethus"
    assert payload["adjuntos"][0]["url_temporal"] == "http://127.0.0.1:9100/incapacidad_demo.pdf"
    assert payload["job"]["callback_url"].startswith("http://127.0.0.1:9000/")


def test_mock_callback_receiver_accepts_authenticated_callback(monkeypatch: pytest.MonkeyPatch):
    receiver = _load_script_module(
        "mock_callback_receiver",
        SCRIPTS_DIR / "mock_callback_receiver.py",
    )
    receiver.reset_received_callbacks()
    monkeypatch.setenv("CALLBACK_TOKEN", "demo-callback")

    client = TestClient(receiver.app)
    response = client.post(
        "/api/internal/automation/jobs/job-ocr-demo-001/result",
        json={
            "job_uuid": "job-ocr-demo-001",
            "incapacidad_uuid": "inc-456",
            "event": "job_completed",
            "status": "success",
            "progress": 100,
            "message": "Job completado exitosamente",
        },
        headers={"Authorization": "Bearer demo-callback"},
    )

    assert response.status_code == 200
    callbacks = client.get("/callbacks").json()["callbacks"]
    assert callbacks[-1]["event"] == "job_completed"


def test_mock_callback_receiver_rejects_invalid_token(monkeypatch: pytest.MonkeyPatch):
    receiver = _load_script_module(
        "mock_callback_receiver",
        SCRIPTS_DIR / "mock_callback_receiver.py",
    )
    receiver.reset_received_callbacks()
    monkeypatch.setenv("CALLBACK_TOKEN", "demo-callback")

    client = TestClient(receiver.app)
    response = client.post(
        "/api/internal/automation/jobs/job-ocr-demo-001/result",
        json={"event": "job_received"},
        headers={"Authorization": "Bearer wrong-token"},
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_run_demo_with_mocks_returns_job_completed_summary():
    demo = _load_script_module(
        "run_ocr_adres_rethus_demo",
        SCRIPTS_DIR / "run_ocr_adres_rethus_demo.py",
    )

    accepted = {
        "job_uuid": "job-ocr-demo-001",
        "incapacidad_uuid": "inc-456",
        "status": "accepted",
    }
    final_callback = {
        "job_uuid": "job-ocr-demo-001",
        "event": "job_completed",
        "status": "success",
        "progress": 100,
        "result": {"ocr": {}, "risk": {}},
    }

    with patch.object(demo, "submit_demo_job", AsyncMock(return_value=accepted)):
        with patch.object(demo, "wait_for_job_completed", AsyncMock(return_value=final_callback)):
            summary = await demo.run_demo(
                api_base_url="http://127.0.0.1:8080",
                callback_base_url="http://127.0.0.1:9000",
                internal_token="demo-internal",
                fixture_path=DEMO_FIXTURE,
                wait=True,
                timeout_seconds=10.0,
            )

    assert summary["accepted_status"] == "accepted"
    assert summary["final_event"] == "job_completed"
    assert summary["has_ocr"] is True
    assert summary["has_risk"] is True
