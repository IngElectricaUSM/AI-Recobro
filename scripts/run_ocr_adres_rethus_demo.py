#!/usr/bin/env python3
"""Envía un job ocr_adres_rethus demo al microservicio y opcionalmente espera job_completed."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_FIXTURE_PATH = (
    PROJECT_ROOT / "app" / "tests" / "fixtures" / "job_ocr_adres_rethus.demo.json"
)


def load_demo_payload(fixture_path: Path) -> dict[str, Any]:
    return json.loads(fixture_path.read_text(encoding="utf-8"))


def build_demo_payload(
    *,
    pdf_base_url: str = "http://127.0.0.1:9100",
    callback_base_url: str = "http://127.0.0.1:9000",
    job_uuid: str = "job-ocr-demo-001",
    pdf_filename: str = "incapacidad_demo.pdf",
    fixture_path: Path = DEFAULT_FIXTURE_PATH,
) -> dict[str, Any]:
    payload = load_demo_payload(fixture_path)
    payload["job"]["uuid"] = job_uuid
    payload["job"]["callback_url"] = (
        f"{callback_base_url.rstrip('/')}/api/internal/automation/jobs/{job_uuid}/result"
    )
    payload["adjuntos"][0]["nombre_original"] = pdf_filename
    payload["adjuntos"][0]["url_temporal"] = f"{pdf_base_url.rstrip('/')}/{pdf_filename}"
    return payload


async def submit_demo_job(
    *,
    api_base_url: str,
    internal_token: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{api_base_url.rstrip('/')}/automation/jobs",
            json=payload,
            headers={"Authorization": f"Bearer {internal_token}"},
        )
        response.raise_for_status()
        return response.json()


async def fetch_callbacks(callback_base_url: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(f"{callback_base_url.rstrip('/')}/callbacks")
        response.raise_for_status()
        body = response.json()
        return body.get("callbacks", [])


async def wait_for_job_completed(
    *,
    callback_base_url: str,
    job_uuid: str,
    timeout_seconds: float = 60.0,
    poll_interval_seconds: float = 0.5,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        callbacks = await fetch_callbacks(callback_base_url)
        for payload in reversed(callbacks):
            if payload.get("job_uuid") != job_uuid:
                continue
            if payload.get("event") == "job_completed":
                return payload
            if payload.get("event") == "job_failed":
                return payload
        await asyncio.sleep(poll_interval_seconds)

    raise TimeoutError(f"No se recibió job_completed para {job_uuid} en {timeout_seconds}s")


def summarize_demo_result(
    accepted: dict[str, Any],
    final_callback: dict[str, Any] | None,
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "accepted_status": accepted.get("status"),
        "job_uuid": accepted.get("job_uuid"),
        "incapacidad_uuid": accepted.get("incapacidad_uuid"),
    }
    if final_callback is None:
        summary["final_event"] = None
        return summary

    summary["final_event"] = final_callback.get("event")
    summary["final_status"] = final_callback.get("status")
    summary["progress"] = final_callback.get("progress")
    if final_callback.get("event") == "job_failed":
        error = final_callback.get("error") or {}
        summary["error_code"] = error.get("code")
        summary["error_detail"] = error.get("safe_detail")
    if final_callback.get("event") == "job_completed":
        result = final_callback.get("result") or {}
        summary["has_ocr"] = "ocr" in result
        summary["has_risk"] = "risk" in result
    return summary


async def run_demo(
    *,
    api_base_url: str,
    callback_base_url: str,
    internal_token: str,
    fixture_path: Path,
    wait: bool,
    timeout_seconds: float,
) -> dict[str, Any]:
    payload = load_demo_payload(fixture_path)
    job_uuid = payload["job"]["uuid"]

    accepted = await submit_demo_job(
        api_base_url=api_base_url,
        internal_token=internal_token,
        payload=payload,
    )

    final_callback = None
    if wait:
        final_callback = await wait_for_job_completed(
            callback_base_url=callback_base_url,
            job_uuid=job_uuid,
            timeout_seconds=timeout_seconds,
        )

    return summarize_demo_result(accepted, final_callback)


def _callback_base_url_from_payload(payload: dict[str, Any]) -> str:
    callback_url = payload["job"]["callback_url"]
    parsed = urlparse(callback_url)
    return f"{parsed.scheme}://{parsed.netloc}"


async def _main_async(args: argparse.Namespace) -> int:
    fixture_path = Path(args.fixture)
    payload = load_demo_payload(fixture_path)
    callback_base_url = _callback_base_url_from_payload(payload)
    internal_token = os.environ.get("INTERNAL_TOKEN", "change-me")

    try:
        summary = await run_demo(
            api_base_url=args.api_url,
            callback_base_url=callback_base_url,
            internal_token=internal_token,
            fixture_path=fixture_path,
            wait=args.wait,
            timeout_seconds=args.timeout,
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

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary.get("final_event") == "job_completed":
        return 0
    if args.wait:
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Demo local ocr_adres_rethus contra AIRecobro",
    )
    parser.add_argument(
        "--fixture",
        default=str(DEFAULT_FIXTURE_PATH),
        help="Payload demo JSON",
    )
    parser.add_argument(
        "--api-url",
        default=os.environ.get("AIRECOBRO_API_URL", "http://127.0.0.1:8080"),
        help="Base URL del microservicio AIRecobro",
    )
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Esperar job_completed en mock callback receiver",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="Timeout en segundos al esperar job_completed",
    )
    args = parser.parse_args()
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
