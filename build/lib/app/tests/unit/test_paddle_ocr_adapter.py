import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest

from app.adapters.ocr.paddle import PaddleOcrAdapter
from app.core.errors import OcrProviderError


def _install_fake_paddleocr():
    fake_paddleocr = ModuleType("paddleocr")

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            pass

        def ocr(self, image_path, cls=True):
            return [
                [
                    [[[0, 0], [1, 0], [1, 1], [0, 1]], ("INCAPACIDAD MEDICA", 0.92)],
                ]
            ]

    fake_paddleocr.PaddleOCR = FakePaddleOCR
    return fake_paddleocr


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


@pytest.mark.asyncio
async def test_paddle_adapter_converts_pdf_pages(tmp_path):
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    fake_paddleocr = _install_fake_paddleocr()
    fake_fitz = ModuleType("fitz")

    class FakePage:
        def get_pixmap(self, dpi=200):
            class Pixmap:
                def save(self, path):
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
            return 2

    fake_fitz.open = lambda path: FakeDocument(path)

    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr, "fitz": fake_fitz}):
        adapter = PaddleOcrAdapter()
        result = await adapter.extract_text(str(pdf_path))

    assert result.pages_processed == 2
    assert result.raw_text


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
