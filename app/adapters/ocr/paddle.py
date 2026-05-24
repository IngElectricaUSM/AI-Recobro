import asyncio
import os
import tempfile
from pathlib import Path

from app.core.errors import OcrProviderError
from app.domain.models import OcrTextResult
from app.domain.rules import OCR_LOW_CONFIDENCE_THRESHOLD

SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
LOW_CONFIDENCE_WARNING = "OCR_LOW_CONFIDENCE"
EMPTY_TEXT_WARNING = "OCR_EMPTY_TEXT"
PDF_CONVERSION_WARNING = "PDF_CONVERSION_FAILED"
PDF_RENDERED_EMPTY_WARNING = "PDF_RENDERED_EMPTY"
PADDLE_EMPTY_RESULT_WARNING = "PADDLE_EMPTY_RESULT"
PADDLE_UNSUPPORTED_RESULT_FORMAT_WARNING = "PADDLE_UNSUPPORTED_RESULT_FORMAT"

PDF_RENDER_DPI = 300
DEBUG_IMAGE_DIR_NAME = "ocr_debug"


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

            self._engine = PaddleOCR(use_angle_cls=True, lang="es")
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
        temp_dir: tempfile.TemporaryDirectory[str] | None = None

        if path.suffix.lower() == ".pdf":
            if _should_save_debug_images():
                output_dir = _debug_output_dir(path)
                output_dir.mkdir(parents=True, exist_ok=True)
                images, conversion_warnings = self._pdf_to_images(path, output_dir)
            else:
                temp_dir = tempfile.TemporaryDirectory(prefix="airecobro_paddle_ocr_")
                images, conversion_warnings = self._pdf_to_images(
                    path,
                    Path(temp_dir.name),
                )
            warnings.extend(conversion_warnings)
        else:
            images = [str(path.resolve())]

        if not images:
            return OcrTextResult(
                raw_text="",
                confidence=0.0,
                pages_processed=1,
                warnings=_dedupe_warnings([PDF_CONVERSION_WARNING, *warnings]),
            )

        engine = self._get_engine()
        page_texts: list[str] = []
        confidences: list[float] = []

        for image_path in images:
            result = self._invoke_engine(engine, image_path)
            page_text, page_confidence, parse_warnings = self._parse_paddle_result(result)
            warnings.extend(parse_warnings)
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
            warnings=_dedupe_warnings(warnings),
        )

    @staticmethod
    def _invoke_engine(engine: object, image_path: str) -> object:
        if hasattr(engine, "predict"):
            return engine.predict(image_path)
        if hasattr(engine, "ocr"):
            return engine.ocr(image_path)
        msg = "El motor PaddleOCR no expone predict() ni ocr()"
        raise OcrProviderError(code="PADDLE_UNSUPPORTED_ENGINE", safe_detail=msg)

    def _pdf_to_images(self, pdf_path: Path, output_dir: Path) -> tuple[list[str], list[str]]:
        warnings: list[str] = []
        try:
            import fitz
        except ImportError as error:
            raise OcrProviderError(
                code="PDF_ENGINE_NOT_INSTALLED",
                safe_detail="PyMuPDF no está instalado para procesar PDF",
            ) from error

        output_dir.mkdir(parents=True, exist_ok=True)
        image_paths: list[str] = []

        try:
            document = fitz.open(pdf_path)
            for page_index in range(len(document)):
                page = document.load_page(page_index)
                pixmap = page.get_pixmap(dpi=PDF_RENDER_DPI, alpha=False)
                if pixmap.width == 0 or pixmap.height == 0:
                    warnings.append(PDF_RENDERED_EMPTY_WARNING)
                    continue

                image_path = output_dir / f"page_{page_index + 1}.png"
                pixmap.save(image_path)
                if not image_path.exists() or image_path.stat().st_size == 0:
                    warnings.append(PDF_RENDERED_EMPTY_WARNING)
                    continue
                image_paths.append(str(image_path))
            document.close()
        except Exception:
            warnings.append(PDF_CONVERSION_WARNING)
            return [], warnings

        if not image_paths and not warnings:
            warnings.append(PDF_RENDERED_EMPTY_WARNING)

        return image_paths, warnings

    @staticmethod
    def _parse_paddle_result(result: object) -> tuple[str, float | None, list[str]]:
        warnings: list[str] = []
        if result is None:
            warnings.append(PADDLE_EMPTY_RESULT_WARNING)
            return "", None, warnings

        pages = result if isinstance(result, list) else [result]
        if not pages:
            warnings.append(PADDLE_EMPTY_RESULT_WARNING)
            return "", None, warnings

        lines: list[str] = []
        confidences: list[float] = []
        recognized_format = False
        unsupported_format = False

        for page in pages:
            page_lines, page_confidences, page_format = _parse_single_page_result(page)
            if page_format == "legacy":
                recognized_format = True
            elif page_format == "paddlex":
                recognized_format = True
            elif page_format == "unsupported":
                unsupported_format = True
            lines.extend(page_lines)
            confidences.extend(page_confidences)

        if unsupported_format and not recognized_format:
            warnings.append(PADDLE_UNSUPPORTED_RESULT_FORMAT_WARNING)
        elif recognized_format and not lines:
            warnings.append(PADDLE_EMPTY_RESULT_WARNING)

        if not lines:
            return "", None, warnings

        average_confidence = sum(confidences) / len(confidences) if confidences else None
        return "\n".join(lines), average_confidence, warnings


def _parse_single_page_result(page: object) -> tuple[list[str], list[float], str]:
    payload = _extract_result_payload(page)
    if payload is not None and _payload_has_recognition_fields(payload):
        lines, confidences = _parse_paddlex_payload(payload)
        return lines, confidences, "paddlex"

    if isinstance(page, list):
        lines, confidences = _parse_legacy_page(page)
        return lines, confidences, "legacy"

    return [], [], "unsupported"


def _extract_result_payload(page: object) -> dict[str, object] | None:
    if hasattr(page, "json"):
        json_attr = getattr(page, "json")
        payload = json_attr() if callable(json_attr) else json_attr
        if isinstance(payload, dict):
            res = payload.get("res")
            if isinstance(res, dict):
                return res
            return payload

    if isinstance(page, dict):
        res = page.get("res")
        if isinstance(res, dict):
            return res
        return page

    return None


def _payload_has_recognition_fields(payload: dict[str, object]) -> bool:
    return any(
        key in payload
        for key in ("rec_texts", "rec_text", "rec_scores", "rec_score")
    )


def _parse_paddlex_payload(payload: dict[str, object]) -> tuple[list[str], list[float]]:
    raw_texts = payload.get("rec_texts", payload.get("rec_text"))
    raw_scores = payload.get("rec_scores", payload.get("rec_score"))

    if raw_texts is None:
        return [], []

    texts = _normalize_text_list(raw_texts)
    scores = _normalize_score_list(raw_scores, expected_len=len(texts))

    lines: list[str] = []
    confidences: list[float] = []
    for text, score in zip(texts, scores, strict=False):
        cleaned = text.strip()
        if not cleaned:
            continue
        lines.append(cleaned)
        if score is not None:
            confidences.append(score)
    return lines, confidences


def _normalize_text_list(raw_texts: object) -> list[str]:
    if isinstance(raw_texts, str):
        return [raw_texts]
    if isinstance(raw_texts, (list, tuple)):
        return [str(text) for text in raw_texts]
    return [str(raw_texts)]


def _normalize_score_list(raw_scores: object, *, expected_len: int) -> list[float | None]:
    if raw_scores is None:
        return [None] * expected_len

    if isinstance(raw_scores, (int, float)):
        return [float(raw_scores)]

    if hasattr(raw_scores, "tolist"):
        raw_scores = raw_scores.tolist()

    if isinstance(raw_scores, (list, tuple)):
        normalized: list[float | None] = []
        for score in raw_scores:
            if score is None:
                normalized.append(None)
            else:
                normalized.append(float(score))
        return normalized

    return [float(raw_scores)]


def _parse_legacy_page(page: list[object]) -> tuple[list[str], list[float]]:
    lines: list[str] = []
    confidences: list[float] = []

    for item in page:
        if not item or not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        text_info = item[1]
        if not text_info or not isinstance(text_info, (list, tuple)) or len(text_info) < 2:
            continue
        text = str(text_info[0]).strip()
        confidence = float(text_info[1])
        if text:
            lines.append(text)
            confidences.append(confidence)

    return lines, confidences


def _should_save_debug_images() -> bool:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    app_env = os.environ.get("APP_ENV", "local").strip().lower()
    if app_env in {"local", "test"}:
        return True
    debug_flag = os.environ.get("PADDLE_OCR_DEBUG_SAVE_IMAGES", "").strip().lower()
    return debug_flag in {"1", "true", "yes", "on"}


def _debug_output_dir(pdf_path: Path) -> Path:
    workspace_root = Path(os.environ.get("JOB_WORKSPACE_ROOT", "/tmp/airecobro/jobs"))
    return workspace_root / DEBUG_IMAGE_DIR_NAME / pdf_path.stem


def _dedupe_warnings(warnings: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for warning in warnings:
        if warning in seen:
            continue
        seen.add(warning)
        deduped.append(warning)
    return deduped
