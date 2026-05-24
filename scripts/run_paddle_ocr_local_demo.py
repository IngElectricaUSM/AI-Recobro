#!/usr/bin/env python3
"""Prueba local controlada: PaddleOCR -> extracción de campos -> evaluación de riesgo."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.adapters.ocr.paddle import SUPPORTED_EXTENSIONS, PaddleOcrAdapter
from app.core.errors import OcrProviderError
from app.domain.models import ExtractedIncapacityFields, OcrTextResult
from app.services.field_extraction_service import FieldExtractionService
from app.services.recommendation_service import RecommendationService
from app.services.risk_service import RiskService
from app.workers.ocr_pipeline_helpers import (
    build_eps_rules,
    build_ocr_result,
    is_ocr_text_usable,
)


def validate_input_file(file_path: Path) -> None:
    if not file_path.exists():
        msg = f"El archivo no existe: {file_path}"
        raise FileNotFoundError(msg)

    if not file_path.is_file():
        msg = f"La ruta no es un archivo: {file_path}"
        raise ValueError(msg)

    if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        msg = "El archivo debe ser PDF, JPG, JPEG o PNG"
        raise ValueError(msg)


def build_safe_output(
    *,
    file_path: Path,
    ocr_text: OcrTextResult,
    extracted_fields: ExtractedIncapacityFields,
    risk_payload: dict[str, Any],
    show_raw_text: bool,
) -> dict[str, Any]:
    ocr_status = "processed" if is_ocr_text_usable(ocr_text) else "error"

    output: dict[str, Any] = {
        "status": "success",
        "file": str(file_path.resolve()),
        "ocr": {
            "status": ocr_status,
            "confidence": ocr_text.confidence,
            "pages_processed": ocr_text.pages_processed,
            "warnings": ocr_text.warnings,
        },
        "extracted_fields": extracted_fields.model_dump(mode="json"),
        "risk": risk_payload,
    }

    if show_raw_text:
        output["raw_text"] = ocr_text.raw_text

    return output


def build_error_output(
    *,
    file_path: Path | None,
    error_type: str,
    error_code: str | None,
    error_detail: str,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": "error",
        "error_type": error_type,
        "error_detail": error_detail,
    }
    if error_code is not None:
        payload["error_code"] = error_code
    if file_path is not None:
        payload["file"] = str(file_path)
    return payload


async def run_paddle_ocr_local_demo(
    *,
    file_path: Path,
    show_raw_text: bool = False,
    ocr_adapter: PaddleOcrAdapter | None = None,
    field_extraction_service: FieldExtractionService | None = None,
    risk_service: RiskService | None = None,
) -> dict[str, Any]:
    validate_input_file(file_path)

    adapter = ocr_adapter or PaddleOcrAdapter()
    extraction_service = field_extraction_service or FieldExtractionService()
    evaluator = risk_service or RiskService(RecommendationService())

    ocr_text = await adapter.extract_text(str(file_path.resolve()))
    extracted_fields = extraction_service.extract_fields(ocr_text.raw_text)
    ocr_result = build_ocr_result(extracted_fields, ocr_text.confidence)

    eps_rules = build_eps_rules(extracted_fields)
    risk_assessment = evaluator.evaluate_risk_and_recommendations(
        ocr=ocr_result,
        adres=None,
        rethus=None,
        attachments=[],
        eps_rules=eps_rules,
    )
    extraction_alerts = evaluator.evaluate_extraction_warnings(
        extracted_fields.extraction_warnings,
    )
    risk_assessment = evaluator.merge_assessments(risk_assessment, extraction_alerts)

    return build_safe_output(
        file_path=file_path,
        ocr_text=ocr_text,
        extracted_fields=extracted_fields,
        risk_payload=risk_assessment.model_dump(mode="json"),
        show_raw_text=show_raw_text,
    )


async def _main_async(args: argparse.Namespace) -> int:
    file_path = Path(args.file)

    try:
        output = await run_paddle_ocr_local_demo(
            file_path=file_path,
            show_raw_text=args.show_raw_text,
        )
    except FileNotFoundError as error:
        print(
            json.dumps(
                build_error_output(
                    file_path=file_path,
                    error_type="FileNotFoundError",
                    error_code=None,
                    error_detail=str(error),
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1
    except ValueError as error:
        print(
            json.dumps(
                build_error_output(
                    file_path=file_path,
                    error_type="ValueError",
                    error_code=None,
                    error_detail=str(error),
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1
    except OcrProviderError as error:
        print(
            json.dumps(
                build_error_output(
                    file_path=file_path,
                    error_type="OcrProviderError",
                    error_code=error.code,
                    error_detail=error.safe_detail,
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1
    except Exception as error:
        print(
            json.dumps(
                build_error_output(
                    file_path=file_path,
                    error_type=type(error).__name__,
                    error_code=None,
                    error_detail=str(error),
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    print(json.dumps(output, ensure_ascii=False, indent=2))
    if output["ocr"]["status"] == "processed":
        return 0
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Demo local PaddleOCR + extracción + riesgo sin servicios externos",
    )
    parser.add_argument(
        "--file",
        required=True,
        help="Ruta local al documento PDF/JPG/PNG",
    )
    parser.add_argument(
        "--show-raw-text",
        action="store_true",
        help="Incluir raw_text completo en la salida (solo debug local)",
    )
    args = parser.parse_args()
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
