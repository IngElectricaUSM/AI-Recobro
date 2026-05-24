import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.errors import AdresProviderError
from app.schemas.callbacks import AdresResult

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "run_adres_web_check.py"


def _load_web_check_module():
    spec = importlib.util.spec_from_file_location("run_adres_web_check", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def web_check():
    return _load_web_check_module()


def test_run_adres_web_check_script_exists():
    assert SCRIPT_PATH.exists()


def test_script_has_no_interactive_input_pauses(web_check):
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    assert "input(" not in source


def test_build_parser_requires_document_args(web_check):
    parser = web_check.build_parser()
    args = parser.parse_args(["--tipo-documento", "CC", "--numero-documento", "1234567890"])

    assert args.tipo_documento == "CC"
    assert args.numero_documento == "1234567890"
    assert args.eps_detectada is None
    assert args.headful is False


def test_build_parser_accepts_optional_fields(web_check):
    parser = web_check.build_parser()
    args = parser.parse_args(
        [
            "--tipo-documento",
            "CC",
            "--numero-documento",
            "1234567890",
            "--eps-detectada",
            "SANITAS",
            "--fecha-inicio",
            "2026-05-01",
            "--headful",
            "--timeout",
            "90",
        ]
    )

    assert args.eps_detectada == "SANITAS"
    assert args.fecha_inicio == "2026-05-01"
    assert args.headful is True
    assert args.timeout == 90.0


def test_parse_fecha_inicio_defaults_to_today(web_check):
    assert web_check.parse_fecha_inicio(None) == date.today()


def test_parse_fecha_inicio_parses_iso_date(web_check):
    assert web_check.parse_fecha_inicio("2026-05-01") == date(2026, 5, 1)


def test_sanitize_document_number_for_output_redacts_value(web_check):
    redacted = web_check.sanitize_document_number_for_output("1002210114")
    assert "1002210114" not in redacted
    assert "***" in redacted


def test_build_evidence_paths_creates_expected_files(web_check, tmp_path: Path):
    paths = web_check.build_evidence_paths(tmp_path, "20260101T120000Z")

    assert paths["dir"] == tmp_path / "20260101T120000Z"
    assert paths["dir"].exists()
    assert paths["screenshot"].name == "page_final.png"
    assert paths["metadata"].name == "check_metadata.json"


def test_build_matches_document_eps(web_check):
    assert web_check.build_matches_document_eps("SANITAS", "SANITAS EPS") is True
    assert web_check.build_matches_document_eps("SANITAS", "SURA") is False
    assert web_check.build_matches_document_eps(None, "SANITAS") is None


def test_output_to_dict_excludes_document_number(web_check):
    output = web_check.AdresWebCheckOutput(
        status="success",
        eps_encontrada="SANITAS",
        estado_afiliacion="ACTIVO",
        regimen="CONTRIBUTIVO",
        vigencia_hasta=date(2026, 5, 1),
        matches_document_eps=True,
        evidence_path="/tmp/adres_web_check/run",
    )
    serialized = json.dumps(output.to_dict(), ensure_ascii=False)

    assert "1234567890" not in serialized
    assert "9876543210" not in serialized
    assert output.to_dict()["eps_encontrada"] == "SANITAS"


@pytest.mark.asyncio
async def test_run_adres_web_check_success_with_injected_adapter(web_check, tmp_path: Path):
    mock_adapter = MagicMock()
    mock_adapter.validate_eps = AsyncMock(
        return_value=AdresResult(
            status="success",
            eps_encontrada="SANITAS",
            estado_afiliacion="ACTIVO",
            regimen="CONTRIBUTIVO",
            vigencia_hasta=date(2026, 5, 1),
        )
    )

    output = await web_check.run_adres_web_check(
        tipo_documento="CC",
        numero_documento="1002210114",
        fecha_inicio=date(2026, 5, 1),
        eps_detectada="SANITAS",
        output_root=tmp_path,
        adapter=mock_adapter,
    )

    assert output.status == "success"
    assert output.eps_encontrada == "SANITAS"
    assert output.matches_document_eps is True
    assert "1002210114" not in json.dumps(output.to_dict(), ensure_ascii=False)
    mock_adapter.validate_eps.assert_awaited_once_with("CC", "1002210114", date(2026, 5, 1))


@pytest.mark.asyncio
async def test_run_adres_web_check_maps_provider_error(web_check, tmp_path: Path):
    mock_adapter = MagicMock()
    mock_adapter.validate_eps = AsyncMock(
        side_effect=AdresProviderError(
            code="ADRES_CAPTCHA_REQUIRED",
            safe_detail="La consulta ADRES requiere captcha o validación humana",
        )
    )

    output = await web_check.run_adres_web_check(
        tipo_documento="CC",
        numero_documento="1002210114",
        fecha_inicio=date(2026, 5, 1),
        output_root=tmp_path,
        adapter=mock_adapter,
    )

    payload = output.to_dict()

    assert output.status == "error"
    assert output.error_code == "ADRES_CAPTCHA_REQUIRED"
    assert payload["error_code"] == "ADRES_CAPTCHA_REQUIRED"
    assert output.evidence_path is not None
    assert payload["evidence_path"] == output.evidence_path
    assert "1002210114" not in json.dumps(payload, ensure_ascii=False)
    assert "<html" not in json.dumps(payload, ensure_ascii=False).lower()
    assert Path(output.metadata_path).exists()
    metadata = json.loads(Path(output.metadata_path).read_text(encoding="utf-8"))
    assert metadata["document_number_redacted"] is True
    assert metadata["status"] == "error"
    assert metadata["error_code"] == "ADRES_CAPTCHA_REQUIRED"
    assert "1002210114" not in json.dumps(metadata, ensure_ascii=False)


@pytest.mark.asyncio
async def test_run_adres_web_check_success_includes_evidence_path(web_check, tmp_path: Path):
    mock_adapter = MagicMock()
    mock_adapter.validate_eps = AsyncMock(
        return_value=AdresResult(
            status="success",
            eps_encontrada="SANITAS",
            estado_afiliacion="ACTIVO",
            regimen="CONTRIBUTIVO",
            vigencia_hasta=date(2026, 5, 1),
        )
    )

    output = await web_check.run_adres_web_check(
        tipo_documento="CC",
        numero_documento="1002210114",
        fecha_inicio=date(2026, 5, 1),
        output_root=tmp_path,
        adapter=mock_adapter,
    )

    payload = output.to_dict()

    assert payload["status"] == "success"
    assert payload["estado_afiliacion"] == "ACTIVO"
    assert payload["regimen"] == "CONTRIBUTIVO"
    assert payload["vigencia_hasta"] == "2026-05-01"
    assert payload["evidence_path"] is not None
    assert Path(payload["evidence_path"]).exists()
    assert "error_code" not in payload
