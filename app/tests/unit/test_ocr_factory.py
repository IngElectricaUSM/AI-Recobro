import sys
from types import ModuleType
from unittest.mock import patch

import pytest

from app.adapters.ocr.factory import get_ocr_adapter
from app.adapters.ocr.mock import MockOcrAdapter
from app.core.config import Settings
from app.core.errors import OcrProviderError


def test_get_ocr_adapter_returns_mock_when_provider_is_mock():
    settings = Settings(ocr_provider="mock")
    adapter = get_ocr_adapter(settings)
    assert isinstance(adapter, MockOcrAdapter)


def test_get_ocr_adapter_returns_mock_when_provider_is_local_alias():
    settings = Settings(ocr_provider="local")
    adapter = get_ocr_adapter(settings)
    assert isinstance(adapter, MockOcrAdapter)


def test_get_ocr_adapter_returns_paddle_when_provider_is_paddle():
    fake_paddleocr = ModuleType("paddleocr")

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            pass

        def ocr(self, image_path, cls=True):
            return [
                [
                    [[[0, 0], [1, 0], [1, 1], [0, 1]], ("TEXTO", 0.95)],
                ]
            ]

    fake_paddleocr.PaddleOCR = FakePaddleOCR

    settings = Settings(ocr_provider="paddle", ocr_fallback_to_mock=False)
    with patch.dict(sys.modules, {"paddleocr": fake_paddleocr}):
        adapter = get_ocr_adapter(settings)

    assert adapter.__class__.__name__ == "PaddleOcrAdapter"


def test_get_ocr_adapter_falls_back_to_mock_when_paddle_missing():
    settings = Settings(ocr_provider="paddle", ocr_fallback_to_mock=True)
    with patch(
        "app.adapters.ocr.paddle.PaddleOcrAdapter",
        side_effect=OcrProviderError(
            code="PADDLE_OCR_NOT_INSTALLED",
            safe_detail="PaddleOCR no está instalado en el entorno",
        ),
    ):
        adapter = get_ocr_adapter(settings)
    assert isinstance(adapter, MockOcrAdapter)


def test_get_ocr_adapter_raises_when_paddle_missing_and_no_fallback():
    settings = Settings(ocr_provider="paddle", ocr_fallback_to_mock=False)
    with patch(
        "app.adapters.ocr.paddle.PaddleOcrAdapter",
        side_effect=OcrProviderError(
            code="PADDLE_OCR_NOT_INSTALLED",
            safe_detail="PaddleOCR no está instalado en el entorno",
        ),
    ):
        with pytest.raises(OcrProviderError) as error_info:
            get_ocr_adapter(settings)
    assert error_info.value.code == "PADDLE_OCR_NOT_INSTALLED"
