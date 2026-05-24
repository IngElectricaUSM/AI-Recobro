import logging
from typing import Any

import pytest

from app.adapters.ocr.mock import MOCK_SAMPLE_RAW_TEXT, MockOcrAdapter
from app.core.config import Settings
from app.domain.enums import JobEvent
from app.schemas.requests import AutomationJobRequest
from app.workers.deps import build_job_runner_dependencies
from app.workers.job_runner import process_job
from app.workers.ocr_pipeline_helpers import (
    append_raw_text_if_allowed,
    should_include_raw_text_in_callbacks,
)


class RecordingCallbackService:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def send_event(self, **kwargs: Any) -> None:
        self.calls.append({"kind": "event", **kwargs})

    async def send_final_event(self, **kwargs: Any) -> None:
        self.calls.append({"kind": "final", **kwargs})


class StubEvidenceService:
    async def download_primary_attachment(self, **kwargs) -> str:
        return "/tmp/test/incapacidad.pdf"


def _request() -> AutomationJobRequest:
    payload = {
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
    return AutomationJobRequest.model_validate(payload)


def _build_deps(
    callback_service: RecordingCallbackService,
    *,
    settings: Settings | None = None,
):
    return build_job_runner_dependencies(
        callback_service=callback_service,  # type: ignore[arg-type]
        ocr_adapter=MockOcrAdapter(),
        evidence_service=StubEvidenceService(),
        settings=settings,
    )


@pytest.mark.parametrize(
    ("app_env", "flag_enabled", "expected"),
    [
        ("local", False, False),
        ("test", False, False),
        ("production", False, False),
        ("local", True, True),
        ("test", True, True),
        ("production", True, False),
        ("staging", True, False),
    ],
)
def test_should_include_raw_text_in_callbacks_by_env_and_flag(
    app_env: str,
    flag_enabled: bool,
    expected: bool,
) -> None:
    settings = Settings(
        app_env=app_env,
        ocr_include_raw_text_in_callbacks=flag_enabled,
    )
    assert should_include_raw_text_in_callbacks(settings) is expected
    assert settings.allow_raw_text_in_callbacks is expected


def test_append_raw_text_if_allowed_omits_by_default() -> None:
    payload = {"ocr": {"status": "processed"}}
    result = append_raw_text_if_allowed(
        payload,
        raw_text="TEXTO MEDICO SECRETO",
        settings=Settings(),
    )
    assert "raw_text" not in result
    assert result is payload


def test_append_raw_text_if_allowed_includes_in_local_with_flag() -> None:
    settings = Settings(app_env="local", ocr_include_raw_text_in_callbacks=True)
    payload = {"ocr": {"status": "processed"}}
    result = append_raw_text_if_allowed(
        payload,
        raw_text="TEXTO MEDICO SECRETO",
        settings=settings,
    )
    assert result["raw_text"] == "TEXTO MEDICO SECRETO"


@pytest.mark.asyncio
async def test_ocr_callbacks_omit_raw_text_by_default() -> None:
    callback_service = RecordingCallbackService()
    deps = _build_deps(callback_service)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    serialized = str(callback_service.calls)
    assert "raw_text" not in serialized
    assert MOCK_SAMPLE_RAW_TEXT not in serialized


@pytest.mark.asyncio
@pytest.mark.parametrize("app_env", ["local", "test"])
async def test_ocr_callbacks_include_raw_text_when_enabled(app_env: str) -> None:
    callback_service = RecordingCallbackService()
    settings = Settings(app_env=app_env, ocr_include_raw_text_in_callbacks=True)
    deps = _build_deps(callback_service, settings=settings)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    ocr_finished = next(
        call for call in callback_service.calls if call.get("event") == JobEvent.OCR_FINISHED
    )
    final_call = next(call for call in callback_service.calls if call["kind"] == "final")

    assert ocr_finished["result_partial"]["raw_text"] == MOCK_SAMPLE_RAW_TEXT
    assert final_call["result"]["raw_text"] == MOCK_SAMPLE_RAW_TEXT


@pytest.mark.asyncio
async def test_ocr_callbacks_omit_raw_text_in_production_even_with_flag() -> None:
    callback_service = RecordingCallbackService()
    settings = Settings(app_env="production", ocr_include_raw_text_in_callbacks=True)
    deps = _build_deps(callback_service, settings=settings)

    await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    serialized = str(callback_service.calls)
    assert "raw_text" not in serialized
    assert MOCK_SAMPLE_RAW_TEXT not in serialized


@pytest.mark.asyncio
async def test_process_job_does_not_log_raw_text_when_flag_enabled(
    caplog: pytest.LogCaptureFixture,
) -> None:
    callback_service = RecordingCallbackService()
    settings = Settings(app_env="local", ocr_include_raw_text_in_callbacks=True)
    deps = _build_deps(callback_service, settings=settings)

    with caplog.at_level(logging.DEBUG, logger="job_runner"):
        await process_job(_request(), callback_service, deps)  # type: ignore[arg-type]

    log_output = caplog.text
    assert MOCK_SAMPLE_RAW_TEXT not in log_output
    assert "raw_text" not in log_output.lower()
