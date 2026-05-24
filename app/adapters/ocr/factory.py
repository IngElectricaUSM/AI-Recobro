from app.adapters.ocr.base import OcrAdapter
from app.adapters.ocr.mock import MockOcrAdapter
from app.core.config import Settings
from app.core.errors import OcrProviderError
from app.core.logging import get_logger

logger = get_logger("ocr_factory")

MOCK_PROVIDERS = {"mock", "local"}


def get_ocr_adapter(settings: Settings) -> OcrAdapter:
    provider = settings.ocr_provider.strip().lower()

    if provider in MOCK_PROVIDERS:
        return MockOcrAdapter()

    if provider == "paddle":
        try:
            from app.adapters.ocr.paddle import PaddleOcrAdapter

            return PaddleOcrAdapter()
        except OcrProviderError as error:
            if settings.ocr_fallback_to_mock:
                logger.warning(
                    "ocr_provider_fallback_to_mock",
                    extra={
                        "event": "ocr_provider_fallback_to_mock",
                        "component": "ocr_factory",
                        "safe_metadata": {"requested_provider": provider, "reason": error.code},
                    },
                )
                return MockOcrAdapter()
            raise

    msg = f"Proveedor OCR no soportado: {provider}"
    raise OcrProviderError(code="OCR_PROVIDER_NOT_SUPPORTED", safe_detail=msg)
