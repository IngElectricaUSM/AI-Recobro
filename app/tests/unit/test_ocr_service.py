import pytest

from app.adapters.ocr.mock import MOCK_SAMPLE_RAW_TEXT, MockOcrAdapter
from app.domain.models import OcrTextResult
from app.services.ocr_service import OcrService


@pytest.mark.asyncio
async def test_mock_ocr_adapter_returns_ocr_text_result():
    adapter = MockOcrAdapter()
    result = await adapter.extract_text("/tmp/sample.pdf")

    assert isinstance(result, OcrTextResult)


@pytest.mark.asyncio
async def test_mock_ocr_adapter_raw_text_is_not_empty():
    adapter = MockOcrAdapter()
    result = await adapter.extract_text("/tmp/sample.pdf")

    assert result.raw_text.strip() != ""


@pytest.mark.asyncio
async def test_mock_ocr_adapter_pages_processed_at_least_one():
    adapter = MockOcrAdapter()
    result = await adapter.extract_text("/tmp/sample.pdf")

    assert result.pages_processed >= 1


@pytest.mark.asyncio
async def test_ocr_service_delegates_to_adapter():
    adapter = MockOcrAdapter()
    service = OcrService(adapter)

    result = await service.extract_text("/tmp/sample.pdf")

    assert result.raw_text == MOCK_SAMPLE_RAW_TEXT
    assert result.confidence == 0.90
