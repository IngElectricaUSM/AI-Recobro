from app.adapters.ocr.base import OcrAdapter
from app.domain.models import OcrTextResult


class OcrService:
    def __init__(self, adapter: OcrAdapter) -> None:
        self._adapter = adapter

    async def extract_text(self, file_path: str) -> OcrTextResult:
        return await self._adapter.extract_text(file_path)
