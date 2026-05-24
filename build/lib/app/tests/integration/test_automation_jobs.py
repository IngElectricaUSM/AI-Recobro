import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import init_app_state
from app.core.config import Settings
from app.main import create_app


def _valid_payload() -> dict:
    return {
        "job": {
            "uuid": "job-123",
            "type": "ocr_adres_rethus",
            "callback_url": "https://laravel-app.com/api/internal/automation/jobs/job-123/result",
        },
        "empresa": {
            "id": 33,
            "tipo_identificacion": "NIT",
            "numero_identificacion": "900123456",
            "razon_social": "EMPRESA SAS",
        },
        "trabajador": {
            "id": 789,
            "tipo_documento": "CC",
            "numero_documento": "123456789",
            "nombres": "JUAN CARLOS",
            "apellidos": "PEREZ LOPEZ",
        },
        "caso_preliminar": {
            "id": 456,
            "uuid": "inc-456",
            "estado_actual": "pendiente_extraccion",
        },
        "adjuntos": [
            {
                "tipo": "CERTIFICADO_INCAPACIDAD",
                "archivo_id": 1001,
                "nombre_original": "incapacidad.pdf",
                "mime_type": "application/pdf",
                "size_kb": 850,
                "url_temporal": "https://storage-temporal.example.com/signed-url",
            }
        ],
    }


@pytest.fixture
def client(tmp_path, monkeypatch):
    sqlite_path = tmp_path / "integration.db"
    workspace_root = tmp_path / "workspaces"
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    monkeypatch.setenv("CALLBACK_TOKEN", "test-callback-token")
    monkeypatch.setenv("LOCAL_SQLITE_PATH", str(sqlite_path))
    monkeypatch.setenv("JOB_WORKSPACE_ROOT", str(workspace_root))
    monkeypatch.setenv("CALLBACK_ALLOWED_HOSTS", "laravel-app.com,localhost")

    settings = Settings()
    init_app_state(settings)
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


def test_create_automation_job_with_valid_token_returns_202(client):
    response = client.post(
        "/automation/jobs",
        json=_valid_payload(),
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 202
    body = response.json()
    assert body["job_uuid"] == "job-123"
    assert body["incapacidad_uuid"] == "inc-456"
    assert body["status"] == "accepted"


def test_create_automation_job_without_token_returns_401(client):
    response = client.post("/automation/jobs", json=_valid_payload())

    assert response.status_code == 401


def test_create_automation_job_with_invalid_token_returns_401(client):
    response = client.post(
        "/automation/jobs",
        json=_valid_payload(),
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


def test_create_automation_job_with_invalid_payload_returns_422(client):
    invalid_payload = _valid_payload()
    invalid_payload["adjuntos"] = []

    response = client.post(
        "/automation/jobs",
        json=invalid_payload,
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "MISSING_ATTACHMENTS"


def test_main_flow_does_not_depend_on_plumbing_package():
    import importlib.util

    import app.api.routes.automation_jobs as automation_jobs_route
    import app.main as main_module
    import app.services.job_service as job_service_module
    import app.workers.job_runner as job_runner_module

    modules_to_inspect = [
        automation_jobs_route,
        main_module,
        job_service_module,
        job_runner_module,
    ]

    for module in modules_to_inspect:
        module_path = module.__file__
        assert module_path is not None
        with open(module_path, encoding="utf-8") as module_file:
            source = module_file.read()
        assert "app.plumbing" not in source

    assert importlib.util.find_spec("app.plumbing") is None
