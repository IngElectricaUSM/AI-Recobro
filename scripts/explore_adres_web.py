#!/usr/bin/env python3
"""Exploración controlada de la fuente web oficial ADRES (sin consulta real)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.adapters.adres.web import DEFAULT_ADRES_SOURCE_URL
from app.core.security import sanitize_url_for_log

DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "tmp" / "adres_exploration"
CAPTCHA_MARKERS = (
    "captcha",
    "recaptcha",
    "hcaptcha",
    "g-recaptcha",
    "cf-turnstile",
)
BLOCKED_MARKERS = (
    "access denied",
    "acceso denegado",
    "forbidden",
    "blocked",
    "bot detected",
    "no autorizado",
)
DOCUMENT_FIELD_MARKERS = (
    "documento",
    "identificacion",
    "identificación",
    "numero",
    "número",
    "tipo",
)


@dataclass(frozen=True)
class AdresExplorationResult:
    status: str
    source_url: str
    evidence_dir: str
    screenshot_path: str | None
    metadata_path: str | None
    iframe_count: int
    automation_assessment: str
    error_code: str | None = None
    error_detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": self.status,
            "source_url": self.source_url,
            "evidence_dir": self.evidence_dir,
            "screenshot_path": self.screenshot_path,
            "metadata_path": self.metadata_path,
            "iframe_count": self.iframe_count,
            "automation_assessment": self.automation_assessment,
        }
        if self.error_code is not None:
            payload["error_code"] = self.error_code
        if self.error_detail is not None:
            payload["error_detail"] = self.error_detail
        return payload


def resolve_source_url(source_url: str | None = None) -> str:
    configured = (source_url or os.environ.get("ADRES_SOURCE_URL", "")).strip()
    return configured or DEFAULT_ADRES_SOURCE_URL


def build_evidence_paths(output_root: Path, run_id: str) -> dict[str, Path]:
    evidence_dir = output_root / run_id
    evidence_dir.mkdir(parents=True, exist_ok=True)
    return {
        "dir": evidence_dir,
        "screenshot": evidence_dir / "page_initial.png",
        "metadata": evidence_dir / "page_metadata.json",
    }


def build_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sanitize_host_from_url(url: str) -> str:
    parsed = urlparse(url)
    return parsed.hostname or "unknown-host"


def collect_iframe_metadata(frames: list[Any]) -> list[dict[str, str | int | None]]:
    iframe_entries: list[dict[str, str | int | None]] = []
    for index, frame in enumerate(frames):
        if index == 0:
            continue
        frame_url = getattr(frame, "url", "") or ""
        raw_name = getattr(frame, "name", None)
        frame_name = raw_name if isinstance(raw_name, str) else None
        iframe_entries.append(
            {
                "index": index,
                "name": frame_name,
                "url_host": sanitize_host_from_url(frame_url) if frame_url else None,
                "url_redacted": sanitize_url_for_log(frame_url) if frame_url else None,
            }
        )
    return iframe_entries


async def collect_form_field_metadata(page: Any) -> list[dict[str, str | None]]:
    fields: list[dict[str, str | None]] = []
    locators = page.locator("input, select, textarea")
    count = await locators.count()
    for index in range(min(count, 50)):
        locator = locators.nth(index)
        name = await _safe_attr(locator, "name")
        field_id = await _safe_attr(locator, "id")
        field_type = await _safe_attr(locator, "type") or "text"
        placeholder = await _safe_attr(locator, "placeholder")
        fields.append(
            {
                "name": name,
                "id": field_id,
                "type": field_type,
                "placeholder": _sanitize_field_hint(placeholder),
            }
        )
    return fields


async def _safe_attr(locator: Any, attribute: str) -> str | None:
    try:
        value = await locator.get_attribute(attribute)
    except TypeError:
        value = locator.get_attribute(attribute)
    except Exception:
        return None
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _sanitize_field_hint(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"\d{4,}", "[redacted]", value)
    return cleaned[:120] or None


def detect_markers(text: str, markers: tuple[str, ...]) -> list[str]:
    lowered = text.lower()
    return [marker for marker in markers if marker in lowered]


def detect_iframe_captcha_markers(
    iframe_entries: list[dict[str, str | int | None]],
) -> list[str]:
    markers: list[str] = []
    for iframe in iframe_entries:
        host = str(iframe.get("url_host") or "").lower()
        redacted = str(iframe.get("url_redacted") or "").lower()
        combined = f"{host} {redacted}"
        if any(marker in combined for marker in ("recaptcha", "hcaptcha", "captcha")):
            markers.append("iframe_captcha_detected")
            break
    return markers


def build_safe_page_metadata(
    *,
    source_url: str,
    page_title: str | None,
    page_url: str | None,
    iframe_entries: list[dict[str, str | int | None]],
    form_fields: list[dict[str, str | None]],
    body_text_sample: str,
) -> dict[str, Any]:
    combined_text = " ".join(
        part
        for part in (
            page_title or "",
            body_text_sample,
            " ".join(field.get("name") or "" for field in form_fields),
            " ".join(field.get("placeholder") or "" for field in form_fields),
        )
        if part
    )

    captcha_markers = detect_markers(combined_text, CAPTCHA_MARKERS)
    captcha_markers.extend(detect_iframe_captcha_markers(iframe_entries))
    blocked_markers = detect_markers(combined_text, BLOCKED_MARKERS)
    document_markers = detect_markers(combined_text, DOCUMENT_FIELD_MARKERS)

    return {
        "source_url": source_url,
        "page_title": page_title,
        "page_url_redacted": sanitize_url_for_log(page_url) if page_url else None,
        "iframe_count": len(iframe_entries),
        "iframes": iframe_entries,
        "form_field_count": len(form_fields),
        "form_fields": form_fields,
        "has_document_fields": bool(document_markers),
        "document_field_markers": document_markers,
        "captcha_markers_detected": captcha_markers,
        "blocked_markers_detected": blocked_markers,
        "automation_assessment": assess_automation_feasibility(
            iframe_count=len(iframe_entries),
            captcha_markers=captcha_markers,
            blocked_markers=blocked_markers,
            has_document_fields=bool(document_markers),
        ),
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }


def assess_automation_feasibility(
    *,
    iframe_count: int,
    captcha_markers: list[str],
    blocked_markers: list[str],
    has_document_fields: bool,
) -> str:
    if blocked_markers:
        return "portal_access_blocked"
    if captcha_markers:
        return "captcha_or_human_required"
    if iframe_count > 0:
        return "iframe_navigation_required"
    if has_document_fields:
        return "form_detected_manual_review_required"
    return "insufficient_structure_detected"


async def _extract_body_text_sample(page: Any) -> str:
    try:
        body_text = await page.locator("body").inner_text(timeout=5_000)
    except Exception:
        return ""
    normalized = re.sub(r"\s+", " ", body_text).strip()
    normalized = re.sub(r"\d{6,}", "[redacted]", normalized)
    return normalized[:500]


async def explore_adres_page(
    page: Any,
    *,
    source_url: str,
    evidence_paths: dict[str, Path],
    timeout_ms: int,
) -> AdresExplorationResult:
    await page.goto(source_url, wait_until="domcontentloaded", timeout=timeout_ms)
    await page.wait_for_timeout(2_000)

    iframe_entries = collect_iframe_metadata(page.frames)
    form_fields = await collect_form_field_metadata(page)
    body_text_sample = await _extract_body_text_sample(page)

    await page.screenshot(path=str(evidence_paths["screenshot"]), full_page=True)

    metadata = build_safe_page_metadata(
        source_url=source_url,
        page_title=await page.title(),
        page_url=page.url,
        iframe_entries=iframe_entries,
        form_fields=form_fields,
        body_text_sample=body_text_sample,
    )
    evidence_paths["metadata"].write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return AdresExplorationResult(
        status="success",
        source_url=source_url,
        evidence_dir=str(evidence_paths["dir"].resolve()),
        screenshot_path=str(evidence_paths["screenshot"].resolve()),
        metadata_path=str(evidence_paths["metadata"].resolve()),
        iframe_count=len(iframe_entries),
        automation_assessment=metadata["automation_assessment"],
    )


def _is_timeout_error(error: Exception) -> bool:
    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    except ImportError:
        return isinstance(error, TimeoutError)
    return isinstance(error, (TimeoutError, PlaywrightTimeoutError))


async def run_adres_exploration(
    *,
    source_url: str | None = None,
    output_root: Path | None = None,
    timeout_seconds: float = 30.0,
    headless: bool = True,
    page: Any | None = None,
    browser_launcher: Any | None = None,
) -> AdresExplorationResult:
    resolved_source_url = resolve_source_url(source_url)
    resolved_output_root = output_root or DEFAULT_OUTPUT_ROOT
    evidence_paths = build_evidence_paths(resolved_output_root, build_run_id())
    timeout_ms = int(timeout_seconds * 1_000)

    if page is not None:
        try:
            return await explore_adres_page(
                page,
                source_url=resolved_source_url,
                evidence_paths=evidence_paths,
                timeout_ms=timeout_ms,
            )
        except TimeoutError as error:
            return _timeout_result(
                source_url=resolved_source_url,
                evidence_paths=evidence_paths,
                detail=str(error),
            )
        except Exception as error:
            if _is_timeout_error(error):
                return _timeout_result(
                    source_url=resolved_source_url,
                    evidence_paths=evidence_paths,
                    detail=str(error),
                )
            return _unexpected_error_result(
                source_url=resolved_source_url,
                evidence_paths=evidence_paths,
                detail=str(error),
            )

    async def _run_with_browser(browser: Any) -> AdresExplorationResult:
        context = await browser.new_context()
        exploration_page = await context.new_page()
        try:
            return await explore_adres_page(
                exploration_page,
                source_url=resolved_source_url,
                evidence_paths=evidence_paths,
                timeout_ms=timeout_ms,
            )
        except Exception as error:
            if _is_timeout_error(error):
                return _timeout_result(
                    source_url=resolved_source_url,
                    evidence_paths=evidence_paths,
                    detail=str(error),
                )
            return _unexpected_error_result(
                source_url=resolved_source_url,
                evidence_paths=evidence_paths,
                detail=str(error),
            )
        finally:
            await context.close()

    if browser_launcher is None:
        from playwright.async_api import async_playwright

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=headless)
            try:
                return await _run_with_browser(browser)
            finally:
                await browser.close()

    browser = await browser_launcher.launch(headless=headless)
    try:
        return await _run_with_browser(browser)
    finally:
        await browser.close()


def _timeout_result(
    *,
    source_url: str,
    evidence_paths: dict[str, Path],
    detail: str,
) -> AdresExplorationResult:
    return AdresExplorationResult(
        status="error",
        source_url=source_url,
        evidence_dir=str(evidence_paths["dir"].resolve()),
        screenshot_path=None,
        metadata_path=None,
        iframe_count=0,
        automation_assessment="portal_timeout",
        error_code="ADRES_PORTAL_TIMEOUT",
        error_detail=detail,
    )


def _unexpected_error_result(
    *,
    source_url: str,
    evidence_paths: dict[str, Path],
    detail: str,
) -> AdresExplorationResult:
    return AdresExplorationResult(
        status="error",
        source_url=source_url,
        evidence_dir=str(evidence_paths["dir"].resolve()),
        screenshot_path=None,
        metadata_path=None,
        iframe_count=0,
        automation_assessment="exploration_failed",
        error_code="ADRES_UNAVAILABLE",
        error_detail=detail,
    )


async def _main_async(args: argparse.Namespace) -> int:
    try:
        result = await run_adres_exploration(
            source_url=args.source_url,
            output_root=Path(args.output_root) if args.output_root else None,
            timeout_seconds=args.timeout,
            headless=not args.headful,
        )
    except Exception as error:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error_type": type(error).__name__,
                    "error_detail": str(error),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0 if result.status == "success" else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Exploración controlada de la fuente web oficial ADRES",
    )
    parser.add_argument(
        "--source-url",
        default=None,
        help="URL ADRES; default ADRES_SOURCE_URL o fuente oficial",
    )
    parser.add_argument(
        "--output-root",
        default=str(DEFAULT_OUTPUT_ROOT),
        help="Directorio raíz para evidencias",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.environ.get("ADRES_TIMEOUT_SECONDS", "30")),
        help="Timeout en segundos para carga inicial",
    )
    parser.add_argument(
        "--headful",
        default=True,
        action="store_true",
        help="Abrir navegador visible (debug local)",
    )
    args = parser.parse_args()
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
