"""Standalone backend entrypoint for both Electron dev mode and PyInstaller exe."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

# Ensure backend/ is on sys.path when running from source
if not getattr(sys, "frozen", False):
    backend_dir = Path(__file__).resolve().parent
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

from app.main import app  # noqa: E402


def main() -> None:
    host = os.getenv("SENTINEL_HOST", "127.0.0.1")
    port = int(os.getenv("SENTINEL_PORT", "8000"))
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
