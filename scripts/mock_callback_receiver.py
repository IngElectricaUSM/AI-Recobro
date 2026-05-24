#!/usr/bin/env python3
"""Mock receiver HTTP para callbacks de AIRecobro en demos locales."""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from threading import Lock
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request, status

_received_callbacks: list[dict[str, Any]] = []
_callbacks_lock = Lock()

app = FastAPI(title="AIRecobro Mock Callback Receiver")


def _expected_callback_token() -> str:
    return os.environ.get("CALLBACK_TOKEN", "change-me")


def _store_callback(payload: dict[str, Any]) -> None:
    with _callbacks_lock:
        _received_callbacks.append(payload)


def get_received_callbacks() -> list[dict[str, Any]]:
    with _callbacks_lock:
        return list(_received_callbacks)


def reset_received_callbacks() -> None:
    with _callbacks_lock:
        _received_callbacks.clear()


def find_final_event(job_uuid: str | None = None) -> dict[str, Any] | None:
    with _callbacks_lock:
        for payload in reversed(_received_callbacks):
            if job_uuid is not None and payload.get("job_uuid") != job_uuid:
                continue
            if payload.get("event") in {"job_completed", "job_failed"}:
                return payload
    return None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/callbacks")
def list_callbacks() -> dict[str, Any]:
    return {"count": len(get_received_callbacks()), "callbacks": get_received_callbacks()}


@app.delete("/callbacks")
def clear_callbacks() -> dict[str, str]:
    reset_received_callbacks()
    return {"status": "cleared"}


@app.post("/api/internal/automation/jobs/{job_uuid}/result")
async def receive_callback(job_uuid: str, request: Request) -> dict[str, str]:
    authorization = request.headers.get("Authorization")
    expected = f"Bearer {_expected_callback_token()}"
    if authorization != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")

    payload = await request.json()
    payload.setdefault("received_at", datetime.now(timezone.utc).isoformat())
    payload.setdefault("path_job_uuid", job_uuid)
    _store_callback(payload)

    event = payload.get("event", "unknown")
    progress = payload.get("progress", "-")
    print(f"[callback] event={event} progress={progress} job_uuid={payload.get('job_uuid')}")

    return {"status": "received"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Mock callback receiver para demos locales")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9000)
    args = parser.parse_args()

    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
