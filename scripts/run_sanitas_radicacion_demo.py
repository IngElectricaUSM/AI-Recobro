#!/usr/bin/env python3
"""Prueba manual controlada de SanitasAdapter con payload fixture local."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_FIXTURE_PATH = (
    PROJECT_ROOT / "app" / "tests" / "fixtures" / "job_radicacion.request.json"
)


@dataclass(frozen=True)
class SafeDemoResult:
    status: str
    eps: str
    flow_type: str
    numero_radicado: str | None = None
    error_code: str | None = None
    error_detail: str | None = None
    evidence_storage_key: str | None = None
    evidence_path: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        payload: dict[str, str | None] = {
            "status": self.status,
            "eps": self.eps,
            "flow_type": self.flow_type,
        }
        if self.numero_radicado is not None:
            payload["numero_radicado"] = self.numero_radicado
        if self.error_code is not None:
            payload["error_code"] = self.error_code
        if self.error_detail is not None:
            payload["error_detail"] = self.error_detail
        if self.evidence_storage_key is not None:
            payload["evidence_storage_key"] = self.evidence_storage_key
        if self.evidence_path is not None:
            payload["evidence_path"] = self.evidence_path
        return payload


def load_fixture_payload(fixture_path: Path) -> dict:
    return json.loads(fixture_path.read_text(encoding="utf-8"))


def resolve_demo_attachment_paths(
    *,
    workspace_path: Path,
    adjuntos: list,
    attachment_paths_env: str | None = None,
) -> list[str]:
    raw_paths = (attachment_paths_env or os.environ.get("SANITAS_DEMO_ATTACHMENT_PATHS", "")).strip()
    if raw_paths:
        local_paths = [entry.strip() for entry in raw_paths.split(",") if entry.strip()]
        missing_paths = [path for path in local_paths if not Path(path).exists()]
        if missing_paths:
            raise FileNotFoundError(
                "Uno o más adjuntos indicados en SANITAS_DEMO_ATTACHMENT_PATHS no existen"
            )
        return local_paths

    workspace_path.mkdir(parents=True, exist_ok=True)
    local_paths: list[str] = []
    for adjunto in adjuntos:
        destination = workspace_path / adjunto.nombre_original
        if not destination.exists():
            destination.write_bytes(b"%PDF-1.4 demo placeholder")
        local_paths.append(str(destination))
    return local_paths


def build_safe_demo_result(result, *, workspace_path: Path) -> SafeDemoResult:
    from app.schemas.callbacks import RpaResult

    assert isinstance(result, RpaResult)

    evidence_storage_key = None
    evidence_path = None
    if result.screenshot_final is not None:
        evidence_storage_key = result.screenshot_final.storage_key
        candidate = workspace_path / (
            "final.png" if result.status == "success" else "error.png"
        )
        if candidate.exists():
            evidence_path = str(candidate)

    return SafeDemoResult(
        status=result.status,
        eps=result.eps,
        flow_type=result.flow_type,
        numero_radicado=result.numero_radicado,
        error_code=result.error.code if result.error is not None else None,
        error_detail=result.error.safe_detail if result.error is not None else None,
        evidence_storage_key=evidence_storage_key,
        evidence_path=evidence_path,
    )


async def run_sanitas_radicacion_demo(
    *,
    fixture_path: Path = DEFAULT_FIXTURE_PATH,
    settings=None,
    adapter=None,
    attachment_paths_env: str | None = None,
) -> SafeDemoResult:
    from app.adapters.eps.sanitas import SanitasAdapter
    from app.core.config import Settings
    from app.domain.rpa_models import RpaContext
    from app.schemas.requests import AutomationJobRequest

    os.environ.setdefault("EPS_USE_MOCK_ADAPTERS", "false")

    payload = load_fixture_payload(fixture_path)
    request = AutomationJobRequest.model_validate(payload)
    assert request.incapacidad is not None
    assert request.radicacion is not None

    resolved_settings = settings or Settings(eps_use_mock_adapters=False)
    workspace_path = (
        Path(resolved_settings.job_workspace_root)
        / request.incapacidad.uuid
        / request.job.uuid
    )

    attachment_paths = resolve_demo_attachment_paths(
        workspace_path=workspace_path,
        adjuntos=request.adjuntos,
        attachment_paths_env=attachment_paths_env,
    )

    context = RpaContext(
        job_uuid=request.job.uuid,
        incapacidad_uuid=request.incapacidad.uuid,
        flow_type=request.job.type,
        empresa=request.empresa,
        trabajador=request.trabajador,
        incapacidad=request.incapacidad,
        medico=request.medico,
        radicacion=request.radicacion,
        adjuntos=request.adjuntos,
        workspace_path=str(workspace_path),
        attachment_paths=attachment_paths,
    )

    sanitas_adapter = adapter or SanitasAdapter(settings=resolved_settings)
    await sanitas_adapter.validate_preconditions(context)
    result = await sanitas_adapter.run(context)
    return build_safe_demo_result(result, workspace_path=workspace_path)


def print_safe_demo_result(result: SafeDemoResult) -> None:
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


async def _main_async(args: argparse.Namespace) -> int:
    try:
        demo_result = await run_sanitas_radicacion_demo(
            fixture_path=Path(args.fixture),
            attachment_paths_env=args.attachment_paths,
        )
    except Exception as error:
        safe_error = {
            "status": "error",
            "error_code": getattr(error, "code", error.__class__.__name__),
            "error_detail": getattr(error, "safe_detail", str(error)),
        }
        print(json.dumps(safe_error, ensure_ascii=False, indent=2))
        return 1

    print_safe_demo_result(demo_result)
    return 0 if demo_result.status == "success" else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ejecuta una prueba manual controlada de radicación Sanitas.",
    )
    parser.add_argument(
        "--fixture",
        default=str(DEFAULT_FIXTURE_PATH),
        help="Ruta al payload fixture de radicación",
    )
    parser.add_argument(
        "--attachment-paths",
        default=None,
        help="Lista separada por comas de PDFs locales (alternativa a SANITAS_DEMO_ATTACHMENT_PATHS)",
    )
    args = parser.parse_args()
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
