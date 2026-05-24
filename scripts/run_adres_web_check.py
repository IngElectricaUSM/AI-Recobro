#!/usr/bin/env python3
"""Prueba local de AdresWebAdapter contra la fuente web oficial ADRES."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.adapters.adres.web import AdresWebAdapter, DEFAULT_ADRES_SOURCE_URL
from app.adapters.verification.factory import get_verification_challenge_handler
from app.core.config import Settings
from app.core.errors import AdresProviderError
from app.core.security import sanitize_url_for_log
from app.schemas.callbacks import AdresResult
from app.services.field_extraction_service import normalize_eps

DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "tmp" / "adres_web_check"

PortalPageFactory = Callable[[], Any]


@dataclass(frozen=True)
class AdresWebCheckOutput:
    status: str
    eps_encontrada: str | None = None
    estado_afiliacion: str | None = None
    regimen: str | None = None
    vigencia_hasta: date | None = None
    matches_document_eps: bool | None = None
    error_code: str | None = None
    error_detail: str | None = None
    evidence_path: str | None = None
    screenshot_path: str | None = None
    metadata_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": self.status,
            "eps_encontrada": self.eps_encontrada,
            "estado_afiliacion": self.estado_afiliacion,
            "regimen": self.regimen,
            "vigencia_hasta": self.vigencia_hasta.isoformat() if self.vigencia_hasta else None,
            "matches_document_eps": self.matches_document_eps,
        }
        if self.error_code is not None:
            payload["error_code"] = self.error_code
        if self.error_detail is not None:
            payload["error_detail"] = self.error_detail
        if self.evidence_path is not None:
            payload["evidence_path"] = self.evidence_path
        if self.screenshot_path is not None:
            payload["screenshot_path"] = self.screenshot_path
        if self.metadata_path is not None:
            payload["metadata_path"] = self.metadata_path
        return payload


def parse_fecha_inicio(value: str | None) -> date:
    if value is None or not value.strip():
        return date.today()
    cleaned = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    msg = "Formato de fecha inválido; use YYYY-MM-DD"
    raise ValueError(msg)


def sanitize_document_number_for_output(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if not digits:
        return "[redacted]"
    if len(digits) <= 4:
        return "[redacted]"
    return f"{digits[:2]}***{digits[-2:]}"


def build_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def build_evidence_paths(output_root: Path, run_id: str) -> dict[str, Path]:
    evidence_dir = output_root / run_id
    evidence_dir.mkdir(parents=True, exist_ok=True)
    return {
        "dir": evidence_dir,
        "screenshot": evidence_dir / "page_final.png",
        "metadata": evidence_dir / "check_metadata.json",
    }


def build_matches_document_eps(
    eps_detectada: str | None,
    eps_encontrada: str | None,
) -> bool | None:
    if eps_detectada is None or eps_encontrada is None:
        return None
    normalized_detected = normalize_eps(eps_detectada)
    normalized_found = normalize_eps(eps_encontrada)
    if normalized_detected is None or normalized_found is None:
        return None
    return normalized_detected == normalized_found


def build_settings(*, timeout_seconds: float) -> Settings:
    return Settings(
        adres_provider="web",
        adres_source_url=os.environ.get("ADRES_SOURCE_URL", DEFAULT_ADRES_SOURCE_URL),
        adres_timeout_seconds=int(timeout_seconds),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Prueba local de AdresWebAdapter (ADRES_PROVIDER=web)",
    )
    parser.add_argument("--tipo-documento", required=True, help="Tipo de documento, ej. CC")
    parser.add_argument("--numero-documento", required=True, help="Número de documento")
    parser.add_argument(
        "--eps-detectada",
        default=None,
        help="EPS detectada en documento para comparar matches_document_eps",
    )
    parser.add_argument(
        "--fecha-inicio",
        default=None,
        help="Fecha inicio incapacidad (YYYY-MM-DD). Default: hoy",
    )
    parser.add_argument(
        "--headful",
        action="store_true",
        help="Abrir navegador visible para depuración local",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.environ.get("ADRES_TIMEOUT_SECONDS", "60")),
        help="Timeout en segundos",
    )
    return parser


def create_portal_page_factory(
    *,
    source_url: str,
    timeout_ms: int,
    headless: bool,
    evidence_paths: dict[str, Path],
    tipo_documento: str,
) -> PortalPageFactory:
    async def portal_page_factory() -> tuple[Any, Callable[[], Any] | None]:
        from playwright.async_api import async_playwright

        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(headless=headless)
        context = await browser.new_context()
        page = await context.new_page()

        async def cleanup() -> None:
            await _capture_screenshot(page, evidence_paths)
            await context.close()
            await browser.close()
            await playwright.stop()

        await page.goto(source_url, wait_until="domcontentloaded", timeout=timeout_ms)
        await page.wait_for_timeout(2_000)
        return page, cleanup

    return portal_page_factory


async def _capture_screenshot(page: Any, evidence_paths: dict[str, Path]) -> None:
    try:
        await page.screenshot(path=str(evidence_paths["screenshot"]), full_page=True)
    except Exception:
        pass


async def _write_evidence_metadata(
    *,
    source_url: str,
    evidence_paths: dict[str, Path],
    tipo_documento: str,
    status: str,
    error_code: str | None = None,
) -> None:
    metadata = {
        "source_url_redacted": sanitize_url_for_log(source_url),
        "tipo_documento": tipo_documento,
        "document_number_redacted": True,
        "status": status,
        "error_code": error_code,
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }
    evidence_paths["metadata"].write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _output_from_adres_result(
    result: AdresResult,
    *,
    eps_detectada: str | None,
    evidence_paths: dict[str, Path],
) -> AdresWebCheckOutput:
    return AdresWebCheckOutput(
        status=result.status,
        eps_encontrada=result.eps_encontrada,
        estado_afiliacion=result.estado_afiliacion,
        regimen=result.regimen,
        vigencia_hasta=result.vigencia_hasta,
        matches_document_eps=build_matches_document_eps(eps_detectada, result.eps_encontrada),
        evidence_path=str(evidence_paths["dir"].resolve()),
        screenshot_path=str(evidence_paths["screenshot"].resolve()),
        metadata_path=str(evidence_paths["metadata"].resolve()),
    )


def _output_from_provider_error(
    error: AdresProviderError,
    *,
    evidence_paths: dict[str, Path],
) -> AdresWebCheckOutput:
    return AdresWebCheckOutput(
        status="error",
        error_code=error.code,
        error_detail=error.safe_detail,
        evidence_path=str(evidence_paths["dir"].resolve()),
        screenshot_path=str(evidence_paths["screenshot"].resolve())
        if evidence_paths["screenshot"].exists()
        else None,
        metadata_path=str(evidence_paths["metadata"].resolve())
        if evidence_paths["metadata"].exists()
        else None,
    )


async def run_adres_web_check(
    *,
    tipo_documento: str,
    numero_documento: str,
    fecha_inicio: date,
    eps_detectada: str | None = None,
    settings: Settings | None = None,
    output_root: Path | None = None,
    headless: bool = True,
    adapter: AdresWebAdapter | None = None,
) -> AdresWebCheckOutput:
    resolved_settings = settings or build_settings(timeout_seconds=60)
    evidence_paths = build_evidence_paths(output_root or DEFAULT_OUTPUT_ROOT, build_run_id())
    timeout_ms = int(resolved_settings.adres_timeout_seconds * 1_000)

    resolved_adapter = adapter
    if resolved_adapter is None:
        portal_page_factory = create_portal_page_factory(
            source_url=resolved_settings.adres_source_url,
            timeout_ms=timeout_ms,
            headless=headless,
            evidence_paths=evidence_paths,
            tipo_documento=tipo_documento,
        )
        resolved_adapter = AdresWebAdapter(
            resolved_settings,
            portal_page_factory=portal_page_factory,
            verification_challenge_handler=get_verification_challenge_handler(resolved_settings),
        )

    try:
        adapter_result = await resolved_adapter.validate_eps(
            tipo_documento,
            numero_documento,
            fecha_inicio,
        )
        await _write_evidence_metadata(
            source_url=resolved_settings.adres_source_url,
            evidence_paths=evidence_paths,
            tipo_documento=tipo_documento,
            status=adapter_result.status,
        )
        return _output_from_adres_result(
            adapter_result,
            eps_detectada=eps_detectada,
            evidence_paths=evidence_paths,
        )
    except AdresProviderError as error:
        await _write_evidence_metadata(
            source_url=resolved_settings.adres_source_url,
            evidence_paths=evidence_paths,
            tipo_documento=tipo_documento,
            status="error",
            error_code=error.code,
        )
        return _output_from_provider_error(error, evidence_paths=evidence_paths)


async def _main_async(args: argparse.Namespace) -> int:
    output = await run_adres_web_check(
        tipo_documento=args.tipo_documento,
        numero_documento=args.numero_documento,
        fecha_inicio=parse_fecha_inicio(args.fecha_inicio),
        eps_detectada=args.eps_detectada,
        settings=build_settings(timeout_seconds=args.timeout),
        headless=not args.headful,
    )
    print(json.dumps(output.to_dict(), ensure_ascii=False, indent=2))
    return 0 if output.status == "success" else 1


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
