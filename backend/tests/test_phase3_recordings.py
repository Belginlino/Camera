"""Phase 3 tests: RecordingService MP4 clip creation, storage usage, Hikvision playback URL, API."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import DVRConfig  # noqa: E402
from app.main import app  # noqa: E402
from app.services.recording_service import RecordingService  # noqa: E402


def test_recording_service_save_clip_and_storage(tmp_path: Path) -> None:
    svc = RecordingService(recordings_dir=tmp_path)
    frames = [np.zeros((120, 160, 3), dtype=np.uint8) for _ in range(10)]
    path, duration, size = svc.save_clip("cam-1", "motion", frames, fps=10.0)
    assert path.exists()
    assert duration == 1.0
    assert size > 0

    usage = svc.get_storage_usage(snapshots_dir=tmp_path)
    assert usage["recordings_count"] == 1
    assert usage["disk_free_gb"] >= 0.0


def test_hikvision_playback_url_builder() -> None:
    cfg = DVRConfig(
        ip="192.168.1.100",
        rtsp_port=554,
        username="admin",
        password="secret",
        default_channel="102",
        rtsp_transport="tcp",
        reconnect_delay_seconds=3.0,
        max_reconnect_delay_seconds=30.0,
        read_timeout_ms=5000,
    )
    t1 = datetime(2026, 12, 8, 10, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 8, 10, 5, 0, tzinfo=timezone.utc)
    url = RecordingService.build_hikvision_playback_url(cfg, 1, t1, t2)
    assert "/Streaming/tracks/101?" in url
    assert "starttime=20261208T100000Z" in url
    assert "endtime=20261208T100500Z" in url


def test_recordings_and_storage_api() -> None:
    with TestClient(app) as client:
        login = client.post("/api/auth/login", data={"username": "admin", "password": "admin123"})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        recs = client.get("/api/recordings", headers=headers)
        assert recs.status_code == 200
        assert isinstance(recs.json(), list)

        storage = client.get("/api/recordings/storage", headers=headers)
        assert storage.status_code == 200
        assert "disk_free_gb" in storage.json()
