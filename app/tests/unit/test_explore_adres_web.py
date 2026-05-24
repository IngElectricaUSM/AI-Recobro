import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "explore_adres_web.py"


def _load_explore_module():
    spec = importlib.util.spec_from_file_location("explore_adres_web", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def explore():
    return _load_explore_module()


def test_explore_adres_web_script_exists():
    assert SCRIPT_PATH.exists()


def test_resolve_source_url_uses_env_default(explore, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ADRES_SOURCE_URL", raising=False)
    assert explore.resolve_source_url() == explore.DEFAULT_ADRES_SOURCE_URL

    monkeypatch.setenv("ADRES_SOURCE_URL", "https://example.test/adres")
    assert explore.resolve_source_url() == "https://example.test/adres"


def test_resolve_source_url_prefers_explicit_argument(explore):
    assert (
        explore.resolve_source_url("https://custom.test/adres")
        == "https://custom.test/adres"
    )


def test_build_evidence_paths_creates_expected_files(explore, tmp_path: Path):
    paths = explore.build_evidence_paths(tmp_path, "20260101T120000Z")

    assert paths["dir"] == tmp_path / "20260101T120000Z"
    assert paths["dir"].exists()
    assert paths["screenshot"].name == "page_initial.png"
    assert paths["metadata"].name == "page_metadata.json"


def test_build_safe_page_metadata_does_not_include_document_numbers(explore):
    metadata = explore.build_safe_page_metadata(
        source_url="https://www.adres.gov.co/consulte-su-eps",
        page_title="Consulte su EPS",
        page_url="https://www.adres.gov.co/consulte-su-eps?foo=bar",
        iframe_entries=[{"index": 1, "name": "frame", "url_host": "apps.adres.gov.co", "url_redacted": "https://apps.adres.gov.co/path?[redacted]"}],
        form_fields=[{"name": "tipoDoc", "id": "tipoDoc", "type": "select", "placeholder": "Tipo documento"}],
        body_text_sample="Consulte su EPS Tipo documento Numero 1234567890",
    )

    serialized = json.dumps(metadata, ensure_ascii=False)
    assert "1234567890" not in serialized
    assert metadata["iframe_count"] == 1
    assert metadata["has_document_fields"] is True
    assert metadata["automation_assessment"] == "iframe_navigation_required"


def test_detect_iframe_captcha_markers(explore):
    markers = explore.detect_iframe_captcha_markers(
        [{"url_host": "www.google.com", "url_redacted": "https://www.google.com/recaptcha/enterprise/anchor?[redacted]"}]
    )
    assert markers == ["iframe_captcha_detected"]


def test_assess_automation_feasibility_captcha(explore):
    assessment = explore.assess_automation_feasibility(
        iframe_count=0,
        captcha_markers=["recaptcha"],
        blocked_markers=[],
        has_document_fields=True,
    )
    assert assessment == "captcha_or_human_required"


@pytest.mark.asyncio
async def test_run_adres_exploration_with_mock_page_does_not_require_real_document(
    explore,
    tmp_path: Path,
):
    mock_page = MagicMock()
    mock_page.frames = [MagicMock(name="main"), MagicMock(name="child", url="https://apps.adres.gov.co/frame")]
    mock_page.locator.return_value.count = AsyncMock(return_value=1)
    mock_page.locator.return_value.nth.return_value.get_attribute = AsyncMock(
        side_effect=lambda attr: {
            "name": "tipoDoc",
            "id": "tipoDoc",
            "type": "select",
            "placeholder": "Tipo",
        }.get(attr)
    )
    mock_page.title = AsyncMock(return_value="Consulte su EPS")
    mock_page.url = "https://www.adres.gov.co/consulte-su-eps"
    mock_page.goto = AsyncMock()
    mock_page.wait_for_timeout = AsyncMock()
    mock_page.screenshot = AsyncMock()
    mock_page.locator.return_value.inner_text = AsyncMock(
        return_value="Consulte su EPS. Tipo documento."
    )

    result = await explore.run_adres_exploration(
        source_url="https://www.adres.gov.co/consulte-su-eps",
        output_root=tmp_path,
        timeout_seconds=5.0,
        page=mock_page,
    )

    assert result.status == "success"
    assert result.source_url == "https://www.adres.gov.co/consulte-su-eps"
    assert result.iframe_count == 1
    assert result.screenshot_path is not None
    assert result.metadata_path is not None
    assert Path(result.metadata_path).exists()
    mock_page.goto.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_adres_exploration_timeout_returns_controlled_error(explore, tmp_path: Path):
    mock_page = MagicMock()
    mock_page.goto = AsyncMock(side_effect=TimeoutError("navigation timeout"))

    result = await explore.run_adres_exploration(
        source_url="https://www.adres.gov.co/consulte-su-eps",
        output_root=tmp_path,
        page=mock_page,
    )

    assert result.status == "error"
    assert result.error_code == "ADRES_PORTAL_TIMEOUT"
    assert result.automation_assessment == "portal_timeout"


def test_exploration_result_output_contains_paths_not_sensitive_html(explore):
    result = explore.AdresExplorationResult(
        status="success",
        source_url="https://www.adres.gov.co/consulte-su-eps",
        evidence_dir="/tmp/adres_exploration/run",
        screenshot_path="/tmp/adres_exploration/run/page_initial.png",
        metadata_path="/tmp/adres_exploration/run/page_metadata.json",
        iframe_count=1,
        automation_assessment="iframe_navigation_required",
    )

    serialized = json.dumps(result.to_dict(), ensure_ascii=False)
    assert "page_initial.png" in serialized
    assert "<html" not in serialized.lower()
    assert "cookie" not in serialized.lower()
