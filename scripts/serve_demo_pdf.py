#!/usr/bin/env python3
"""Sirve el PDF demo por HTTP para pruebas locales de descarga de adjuntos."""

from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRECTORY = PROJECT_ROOT / "app" / "tests" / "fixtures" / "demo"


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor HTTP local para PDF demo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9100)
    parser.add_argument("--directory", default=str(DEFAULT_DIRECTORY))
    args = parser.parse_args()

    directory = Path(args.directory).resolve()
    if not directory.exists():
        raise SystemExit(f"Directorio no encontrado: {directory}")

    handler = partial(SimpleHTTPRequestHandler, directory=str(directory))
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Serving demo PDFs from {directory} at http://{args.host}:{args.port}/")
    server.serve_forever()


if __name__ == "__main__":
    main()
