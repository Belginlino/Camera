"""Database backup utility for Sentinel NVR (SQLite & PostgreSQL)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import AppSettings, PROJECT_ROOT  # noqa: E402


def backup_database(output_dir: Path | None = None) -> Path:
    settings = AppSettings.from_env()
    dest_dir = output_dir or (PROJECT_ROOT / "data" / "backups")
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    if settings.database_url.startswith("sqlite:///"):
        db_path = Path(settings.database_url.replace("sqlite:///", "", 1))
        if not db_path.is_absolute():
            db_path = PROJECT_ROOT / db_path
        out_file = dest_dir / f"surveillance_{stamp}.db"
        shutil.copy2(db_path, out_file)
        return out_file

    out_file = dest_dir / f"surveillance_{stamp}.sql"
    pg_url = settings.database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    subprocess.run(["pg_dump", pg_url, "-f", str(out_file)], check=True)
    return out_file


if __name__ == "__main__":
    path = backup_database()
    print(f"Backup created: {path}")
