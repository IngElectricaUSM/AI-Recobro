from typing import Protocol

from app.domain.models import OcrTextResult


class OcrAdapter(Protocol):
    async def extract_text(self, file_path: str) -> OcrTextResult:
        ...
