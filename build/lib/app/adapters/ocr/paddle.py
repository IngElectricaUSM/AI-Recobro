import asyncio
from pathlib import Path

from app.core.errors import OcrProviderError
from app.domain.models import OcrTextResult
from app.domain.rules import OCR_LOW_CONFIDENCE_THRESHOLD

SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
LOW_CONFIDENCE_WARNING = "OCR_LOW_CONFIDENCE"
EMPTY_TEXT_WARNING = "OCR_EMPTY_TEXT"
PDF_CONVERSION_WARNING = "PDF_CONVERSION_FAILED"


class PaddleOcrAdapter:
    def __init__(self) -> None:
        self._engine: object | None = None
        self._ensure_dependencies()

    @staticmethod
    def _ensure_dependencies() -> None:
        try:
            import paddleocr  # noqa: F401
        except ImportError as error:
            raise OcrProviderError(
                code="PADDLE_OCR_NOT_INSTALLED",
                safe_detail="PaddleOCR no está instalado en el entorno",
            ) from error

    def _get_engine(self):
        if self._engine is None:
            from paddleocr import PaddleOCR

            self._engine = PaddleOCR(use_angle_cls=True, lang="es", show_log=False)
        return self._engine

    async def extract_text(self, file_path: str) -> OcrTextResult:
        return await asyncio.to_thread(self._extract_text_sync, file_path)

    def _extract_text_sync(self, file_path: str) -> OcrTextResult:
        path = Path(file_path)
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise OcrProviderError(
                code="OCR_UNSUPPORTED_FILE_TYPE",
                safe_detail="El archivo no es un PDF, JPG o PNG soportado",
            )

        warnings: list[str] = []
        if path.suffix.lower() == ".pdf":
            images, conversion_warnings = self._pdf_to_images(path)
            warnings.extend(conversion_warnings)
        else:
            images = [str(path)]

        if not images:
            return OcrTextResult(
                raw_text="",
                confidence=0.0,
                pages_processed=0,
                warnings=[PDF_CONVERSION_WARNING],
            )

        engine = self._get_engine()
        page_texts: list[str] = []
        confidences: list[float] = []

        for image_path in images:
            result = engine.ocr(image_path, cls=True)
            page_text, page_confidence = self._parse_paddle_result(result)
            if page_text:
                page_texts.append(page_text)
            if page_confidence is not None:
                confidences.append(page_confidence)

        raw_text = "\n".join(page_texts).strip()
        average_confidence = (
            sum(confidences) / len(confidences) if confidences else None
        )

        if not raw_text:
            warnings.append(EMPTY_TEXT_WARNING)
        if average_confidence is not None and average_confidence < OCR_LOW_CONFIDENCE_THRESHOLD:
            warnings.append(LOW_CONFIDENCE_WARNING)

        return OcrTextResult(
            raw_text=raw_text,
            confidence=average_confidence,
            pages_processed=len(images),
            warnings=warnings,
        )

    def _pdf_to_images(self, pdf_path: Path) -> tuple[list[str], list[str]]:
        warnings: list[str] = []
        try:
            import fitz
        except ImportError as error:
            raise OcrProviderError(
                code="PDF_ENGINE_NOT_INSTALLED",
                safe_detail="PyMuPDF no está instalado para procesar PDF",
            ) from error

        output_dir = pdf_path.parent / "ocr_pages"
        output_dir.mkdir(parents=True, exist_ok=True)
        image_paths: list[str] = []

        try:
            document = fitz.open(pdf_path)
            for page_index in range(len(document)):
                page = document.load_page(page_index)
                pixmap = page.get_pixmap(dpi=200)
                image_path = output_dir / f"page_{page_index + 1}.png"
                pixmap.save(image_path)
                image_paths.append(str(image_path))
            document.close()
        except Exception:
            warnings.append(PDF_CONVERSION_WARNING)
            return [], warnings

        return image_paths, warnings

    @staticmethod
    def _parse_paddle_result(result: object) -> tuple[str, float | None]:
        if not result:
            return "", None

        lines: list[str] = []
        confidences: list[float] = []

        for page in result:
            if not page:
                continue
            for item in page:
                if not item or len(item) < 2:
                    continue
                text_info = item[1]
                if not text_info or len(text_info) < 2:
                    continue
                text = str(text_info[0]).strip()
                confidence = float(text_info[1])
                if text:
                    lines.append(text)
                    confidences.append(confidence)

        if not lines:
            return "", None

        average_confidence = sum(confidences) / len(confidences)
        return "\n".join(lines), average_confidence
