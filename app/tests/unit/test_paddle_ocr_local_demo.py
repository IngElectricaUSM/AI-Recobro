import argparse
import importlib.util
import io
import json
import sys
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.domain.enums import RiskOverallStatus, Severity
from app.domain.models import ExtractedIncapacityFields, OcrTextResult
from app.schemas.callbacks import RiskAlert, RiskAssessment

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "run_paddle_ocr_local_demo.py"


def _load_demo_module():
    spec = importlib.util.spec_from_file_location("run_paddle_ocr_local_demo", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def demo():
    return _load_demo_module()


def test_run_paddle_ocr_local_demo_script_exists():
    assert SCRIPT_PATH.exists()


def test_validate_input_file_rejects_missing_file(demo, tmp_path: Path):
    missing_file = tmp_path / "no_existe.pdf"

    with pytest.raises(FileNotFoundError, match="no existe"):
        demo.validate_input_file(missing_file)


def test_validate_input_file_rejects_unsupported_extension(demo, tmp_path: Path):
    unsupported = tmp_path / "documento.txt"
    unsupported.write_text("texto", encoding="utf-8")

    with pytest.raises(ValueError, match="PDF, JPG, JPEG o PNG"):
        demo.validate_input_file(unsupported)


@pytest.mark.asyncio
async def test_run_paddle_ocr_local_demo_pipeline_calls_services(demo, tmp_path: Path):
    document = tmp_path / "incapacidad.png"
    document.write_bytes(b"fake-png")

    ocr_text = OcrTextResult(
        raw_text=(
            "Paciente: JUAN PEREZ\n"
            "CC: 123456789\n"
            "Fecha inicio: 01/01/2026\n"
            "Fecha fin: 05/01/2026\n"
            "Dias: 5\n"
            "EPS: SANITAS\n"
            "Diagnostico: Gripe\n"
            "Medico: DR TEST\n"
            "RM: 12345"
        ),
        confidence=0.91,
        pages_processed=1,
        warnings=[],
    )
    extracted_fields = ExtractedIncapacityFields(
        trabajador_nombre="JUAN PEREZ",
        trabajador_documento="123456789",
        fecha_inicio=date(2026, 1, 1),
        fecha_fin=date(2026, 1, 5),
        dias_incapacidad=5,
        eps_detectada="SANITAS",
        diagnostico="Gripe",
        medico_nombre="DR TEST",
        registro_medico="12345",
    )
    risk_assessment = RiskAssessment(
        overall_status=RiskOverallStatus.SIN_ALERTAS,
        alerts=[],
    )

    mock_adapter = MagicMock()
    mock_adapter.extract_text = AsyncMock(return_value=ocr_text)

    mock_extraction = MagicMock()
    mock_extraction.extract_fields.return_value = extracted_fields

    mock_risk = MagicMock()
    mock_risk.evaluate_risk_and_recommendations.return_value = risk_assessment
    mock_risk.evaluate_extraction_warnings.return_value = []
    mock_risk.merge_assessments.return_value = risk_assessment

    result = await demo.run_paddle_ocr_local_demo(
        file_path=document,
        show_raw_text=False,
        ocr_adapter=mock_adapter,
        field_extraction_service=mock_extraction,
        risk_service=mock_risk,
    )

    mock_adapter.extract_text.assert_awaited_once_with(str(document.resolve()))
    mock_extraction.extract_fields.assert_called_once_with(ocr_text.raw_text)
    mock_risk.evaluate_risk_and_recommendations.assert_called_once()
    mock_risk.evaluate_extraction_warnings.assert_called_once()
    mock_risk.merge_assessments.assert_called_once()

    assert result["status"] == "success"
    assert result["ocr"]["status"] == "processed"
    assert result["ocr"]["confidence"] == pytest.approx(0.91)
    assert result["ocr"]["pages_processed"] == 1
    assert result["extracted_fields"]["trabajador_nombre"] == "JUAN PEREZ"
    assert result["risk"]["overall_status"] == RiskOverallStatus.SIN_ALERTAS.value
    assert "raw_text" not in result


def test_build_safe_output_omits_raw_text_by_default(demo):
    ocr_text = OcrTextResult(
        raw_text="TEXTO COMPLETO SENSIBLE DE INCAPACIDAD",
        confidence=0.8,
        pages_processed=1,
        warnings=[],
    )
    extracted_fields = ExtractedIncapacityFields()
    risk_payload = RiskAssessment(overall_status=RiskOverallStatus.SIN_ALERTAS, alerts=[]).model_dump(
        mode="json",
    )

    output = demo.build_safe_output(
        file_path=Path("/tmp/incapacidad.pdf"),
        ocr_text=ocr_text,
        extracted_fields=extracted_fields,
        risk_payload=risk_payload,
        show_raw_text=False,
    )

    serialized = json.dumps(output, ensure_ascii=False)
    assert "TEXTO COMPLETO SENSIBLE DE INCAPACIDAD" not in serialized
    assert "raw_text" not in output


def test_build_safe_output_includes_raw_text_only_when_requested(demo):
    ocr_text = OcrTextResult(
        raw_text="TEXTO COMPLETO SENSIBLE DE INCAPACIDAD",
        confidence=0.8,
        pages_processed=1,
        warnings=[],
    )
    extracted_fields = ExtractedIncapacityFields()
    risk_payload = RiskAssessment(overall_status=RiskOverallStatus.SIN_ALERTAS, alerts=[]).model_dump(
        mode="json",
    )

    output = demo.build_safe_output(
        file_path=Path("/tmp/incapacidad.pdf"),
        ocr_text=ocr_text,
        extracted_fields=extracted_fields,
        risk_payload=risk_payload,
        show_raw_text=True,
    )

    assert output["raw_text"] == "TEXTO COMPLETO SENSIBLE DE INCAPACIDAD"


@pytest.mark.asyncio
async def test_main_does_not_print_raw_text_by_default(demo, tmp_path: Path, monkeypatch):
    document = tmp_path / "incapacidad.png"
    document.write_bytes(b"fake-png")

    secret_raw_text = "RAW_TEXT_SECRETO_NO_DEBE_APARECER_EN_SALIDA"
    ocr_text = OcrTextResult(
        raw_text=secret_raw_text,
        confidence=0.88,
        pages_processed=1,
        warnings=[],
    )
    extracted_fields = ExtractedIncapacityFields(
        trabajador_nombre="PACIENTE",
        trabajador_documento="123",
        fecha_inicio=date(2026, 1, 1),
        diagnostico="Test",
    )
    risk_assessment = RiskAssessment(
        overall_status=RiskOverallStatus.REQUIERE_REVISION,
        alerts=[
            RiskAlert(
                code="MISSING_DAYS",
                severity=Severity.WARNING,
                message="Faltan dias",
                source="ocr",
                blocking=False,
            )
        ],
    )

    mock_adapter = MagicMock()
    mock_adapter.extract_text = AsyncMock(return_value=ocr_text)
    mock_extraction = MagicMock()
    mock_extraction.extract_fields.return_value = extracted_fields
    mock_risk = MagicMock()
    mock_risk.evaluate_risk_and_recommendations.return_value = risk_assessment
    mock_risk.evaluate_extraction_warnings.return_value = []
    mock_risk.merge_assessments.return_value = risk_assessment

    monkeypatch.setattr(
        demo,
        "run_paddle_ocr_local_demo",
        AsyncMock(
            return_value=demo.build_safe_output(
                file_path=document,
                ocr_text=ocr_text,
                extracted_fields=extracted_fields,
                risk_payload=risk_assessment.model_dump(mode="json"),
                show_raw_text=False,
            )
        ),
    )

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        exit_code = await demo._main_async(
            argparse.Namespace(file=str(document), show_raw_text=False),
        )

    output_text = buffer.getvalue()
    assert exit_code == 0
    assert secret_raw_text not in output_text
    assert '"raw_text"' not in output_text


@pytest.mark.asyncio
async def test_main_prints_raw_text_with_show_raw_text_flag(demo, tmp_path: Path, monkeypatch):
    document = tmp_path / "incapacidad.png"
    document.write_bytes(b"fake-png")

    secret_raw_text = "RAW_TEXT_VISIBLE_SOLO_CON_FLAG"
    ocr_text = OcrTextResult(
        raw_text=secret_raw_text,
        confidence=0.88,
        pages_processed=1,
        warnings=[],
    )
    extracted_fields = ExtractedIncapacityFields(
        trabajador_nombre="PACIENTE",
        trabajador_documento="123",
        fecha_inicio=date(2026, 1, 1),
        diagnostico="Test",
    )
    risk_assessment = RiskAssessment(overall_status=RiskOverallStatus.SIN_ALERTAS, alerts=[])

    monkeypatch.setattr(
        demo,
        "run_paddle_ocr_local_demo",
        AsyncMock(
            return_value=demo.build_safe_output(
                file_path=document,
                ocr_text=ocr_text,
                extracted_fields=extracted_fields,
                risk_payload=risk_assessment.model_dump(mode="json"),
                show_raw_text=True,
            )
        ),
    )

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        exit_code = await demo._main_async(
            argparse.Namespace(file=str(document), show_raw_text=True),
        )

    output_text = buffer.getvalue()
    assert exit_code == 0
    assert secret_raw_text in output_text


@pytest.mark.asyncio
async def test_main_returns_error_for_missing_file(demo, tmp_path: Path):
    missing_file = tmp_path / "missing.pdf"

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        exit_code = await demo._main_async(
            argparse.Namespace(file=str(missing_file), show_raw_text=False),
        )

    payload = json.loads(buffer.getvalue())
    assert exit_code == 1
    assert payload["status"] == "error"
    assert payload["error_type"] == "FileNotFoundError"


def test_script_uses_paddle_adapter_class_not_mock(demo):
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    assert "PaddleOcrAdapter" in source
    assert "MockOcrAdapter" not in source


@pytest.mark.asyncio
async def test_run_with_fake_paddleocr_when_installed(tmp_path: Path):
    demo = _load_demo_module()
    image_path = tmp_path / "doc.png"
    image_path.write_bytes(b"fake-png")

    fake_paddleocr = ModuleType("paddleocr")

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            pass

        def ocr(self, image_path, cls=True):
            return [
                [
                    [
                        [[0, 0], [1, 0], [1, 1], [0, 1]],
                        (
                            "Paciente: JUAN PEREZ\nDiagnostico: Gripe\nFecha inicio: 01/01/2026",
                            0.9,
                        ),
                    ],
                ]
            ]

    fake_paddleocr.PaddleOCR = FakePaddleOCR

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr}):
        result = await demo.run_paddle_ocr_local_demo(
            file_path=image_path,
            show_raw_text=False,
        )

    assert result["ocr"]["status"] == "processed"
    assert result["extracted_fields"]["trabajador_nombre"] == "JUAN PEREZ"
    assert result["extracted_fields"]["diagnostico"] == "Gripe"
    assert "raw_text" not in result
