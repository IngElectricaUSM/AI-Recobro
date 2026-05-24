import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import pytest

from app.adapters.ocr.paddle import (
    PADDLE_EMPTY_RESULT_WARNING,
    PADDLE_UNSUPPORTED_RESULT_FORMAT_WARNING,
    PDF_RENDERED_EMPTY_WARNING,
    PaddleOcrAdapter,
)
from app.core.errors import OcrProviderError


def _install_fake_paddleocr(*, ocr_result=None):
    fake_paddleocr = ModuleType("paddleocr")

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            pass

        def ocr(self, image_path, cls=True):
            if ocr_result is not None:
                return ocr_result
            return [
                [
                    [[[0, 0], [1, 0], [1, 1], [0, 1]], ("INCAPACIDAD MEDICA", 0.92)],
                ]
            ]

        def predict(self, image_path):
            if ocr_result is not None:
                return ocr_result
            return self.ocr(image_path)

    fake_paddleocr.PaddleOCR = FakePaddleOCR
    return fake_paddleocr


def _install_fake_fitz(*, pages: int = 2, empty_page: bool = False):
    fake_fitz = ModuleType("fitz")

    class FakePage:
        def get_pixmap(self, dpi=300, alpha=False):
            class Pixmap:
                width = 0 if empty_page else 1200
                height = 0 if empty_page else 1600

                def save(self, path):
                    if not empty_page:
                        Path(path).write_bytes(b"png-page")

            return Pixmap()

    class FakeDocument:
        def __init__(self, _path):
            pass

        def load_page(self, index):
            return FakePage()

        def close(self):
            return None

        def __len__(self):
            return pages

    fake_fitz.open = lambda path: FakeDocument(path)
    return fake_fitz


@pytest.mark.asyncio
async def test_paddle_adapter_processes_image(tmp_path):
    image_path = tmp_path / "doc.png"
    image_path.write_bytes(b"fake-png")

    fake_paddleocr = _install_fake_paddleocr()
    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr}):
        adapter = PaddleOcrAdapter()
        result = await adapter.extract_text(str(image_path))

    assert "INCAPACIDAD MEDICA" in result.raw_text
    assert result.confidence == pytest.approx(0.92)
    assert result.pages_processed == 1


@pytest.mark.asyncio
async def test_paddle_adapter_returns_empty_text_warning(tmp_path):
    image_path = tmp_path / "doc.jpg"
    image_path.write_bytes(b"fake-jpg")

    fake_paddleocr = ModuleType("paddleocr")

    class EmptyPaddleOCR:
        def __init__(self, **kwargs):
            pass

        def ocr(self, image_path, cls=True):
            return [[]]

    fake_paddleocr.PaddleOCR = EmptyPaddleOCR

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr}):
        adapter = PaddleOcrAdapter()
        result = await adapter.extract_text(str(image_path))

    assert result.raw_text == ""
    assert "OCR_EMPTY_TEXT" in result.warnings
    assert PADDLE_EMPTY_RESULT_WARNING in result.warnings


@pytest.mark.asyncio
async def test_paddle_adapter_converts_pdf_pages_to_images(tmp_path, monkeypatch):
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")
    debug_dir = tmp_path / "jobs" / "ocr_debug" / "doc"
    monkeypatch.setenv("JOB_WORKSPACE_ROOT", str(tmp_path / "jobs"))
    monkeypatch.setenv("APP_ENV", "local")

    fake_paddleocr = _install_fake_paddleocr()
    fake_fitz = _install_fake_fitz(pages=2)

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr, "fitz": fake_fitz}):
        adapter = PaddleOcrAdapter()
        result = await adapter.extract_text(str(pdf_path))

    assert result.pages_processed == 2
    assert result.raw_text
    assert (debug_dir / "page_1.png").exists()
    assert (debug_dir / "page_2.png").exists()


@pytest.mark.asyncio
async def test_paddle_adapter_parses_paddlex_rec_texts_format(tmp_path):
    image_path = tmp_path / "doc.png"
    image_path.write_bytes(b"fake-png")

    paddlex_result = [
        SimpleNamespace(
            json={
                "res": {
                    "rec_texts": ["Paciente: JUAN PEREZ", "Diagnostico: Gripe"],
                    "rec_scores": [0.95, 0.88],
                }
            }
        )
    ]

    fake_paddleocr = ModuleType("paddleocr")

    class PaddleXEngine:
        def __init__(self, **kwargs):
            pass

        def predict(self, image_path):
            return paddlex_result

    fake_paddleocr.PaddleOCR = PaddleXEngine

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr}):
        adapter = PaddleOcrAdapter()
        result = await adapter.extract_text(str(image_path))

    assert "Paciente: JUAN PEREZ" in result.raw_text
    assert "Diagnostico: Gripe" in result.raw_text
    assert result.confidence == pytest.approx((0.95 + 0.88) / 2)
    assert PADDLE_EMPTY_RESULT_WARNING not in result.warnings


@pytest.mark.asyncio
async def test_paddle_adapter_paddlex_empty_result_adds_paddle_empty_warning(tmp_path):
    image_path = tmp_path / "doc.png"
    image_path.write_bytes(b"fake-png")

    paddlex_result = [
        SimpleNamespace(
            json={
                "res": {
                    "rec_texts": [],
                    "rec_scores": [],
                }
            }
        )
    ]

    fake_paddleocr = ModuleType("paddleocr")

    class PaddleXEngine:
        def __init__(self, **kwargs):
            pass

        def predict(self, image_path):
            return paddlex_result

    fake_paddleocr.PaddleOCR = PaddleXEngine

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr}):
        adapter = PaddleOcrAdapter()
        result = await adapter.extract_text(str(image_path))

    assert result.raw_text == ""
    assert PADDLE_EMPTY_RESULT_WARNING in result.warnings
    assert "OCR_EMPTY_TEXT" in result.warnings


@pytest.mark.asyncio
async def test_paddle_adapter_unexpected_format_adds_unsupported_warning(tmp_path):
    image_path = tmp_path / "doc.png"
    image_path.write_bytes(b"fake-png")

    fake_paddleocr = ModuleType("paddleocr")

    class WeirdEngine:
        def __init__(self, **kwargs):
            pass

        def predict(self, image_path):
            return [{"unexpected": "structure"}]

    fake_paddleocr.PaddleOCR = WeirdEngine

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr}):
        adapter = PaddleOcrAdapter()
        result = await adapter.extract_text(str(image_path))

    assert result.raw_text == ""
    assert PADDLE_UNSUPPORTED_RESULT_FORMAT_WARNING in result.warnings
    assert "OCR_EMPTY_TEXT" in result.warnings


@pytest.mark.asyncio
async def test_paddle_adapter_pdf_rendered_empty_warning(tmp_path, monkeypatch):
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    fake_paddleocr = _install_fake_paddleocr()
    fake_fitz = _install_fake_fitz(pages=1, empty_page=True)

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr, "fitz": fake_fitz}):
        with patch("app.adapters.ocr.paddle._should_save_debug_images", return_value=False):
            adapter = PaddleOcrAdapter()
            result = await adapter.extract_text(str(pdf_path))

    assert result.raw_text == ""
    assert PDF_RENDERED_EMPTY_WARNING in result.warnings


@pytest.mark.asyncio
async def test_paddle_adapter_does_not_persist_pdf_images_outside_debug_in_production(
    tmp_path,
    monkeypatch,
):
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JOB_WORKSPACE_ROOT", str(tmp_path / "jobs"))

    fake_paddleocr = _install_fake_paddleocr()
    fake_fitz = _install_fake_fitz(pages=1)

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr, "fitz": fake_fitz}):
        with patch("app.adapters.ocr.paddle._should_save_debug_images", return_value=False):
            adapter = PaddleOcrAdapter()
            await adapter.extract_text(str(pdf_path))

    assert not (pdf_path.parent / "ocr_pages").exists()
    assert not (tmp_path / "jobs" / "ocr_debug" / "doc").exists()


def test_paddle_adapter_raises_when_paddle_not_installed():
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "paddleocr":
            raise ImportError("No module named 'paddleocr'")
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=fake_import):
        with pytest.raises(OcrProviderError) as error_info:
            PaddleOcrAdapter()
    assert error_info.value.code == "PADDLE_OCR_NOT_INSTALLED"


def test_parse_paddle_result_does_not_expose_raw_text_in_warnings():
    text, confidence, warnings = PaddleOcrAdapter._parse_paddle_result(
        [
            SimpleNamespace(
                json={
                    "res": {
                        "rec_texts": ["TEXTO SECRETO DE INCAPACIDAD"],
                        "rec_scores": [0.99],
                    }
                }
            )
        ]
    )

    assert "TEXTO SECRETO DE INCAPACIDAD" in text
    assert confidence == pytest.approx(0.99)
    assert all("TEXTO SECRETO" not in warning for warning in warnings)
