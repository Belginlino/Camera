"""Phase 2 tests: polygon intrusion, line crossing, entry/exit, loitering, suppression, /api/zones."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
from app.models.events import BoundingBox, DetectionBox  # noqa: E402
from app.services.zone_analytics import ZoneAnalyticsService, ZoneRule  # noqa: E402


def _det(x1: int, y1: int, x2: int, y2: int, track_id: int = 1) -> DetectionBox:
    return DetectionBox(
        label="person",
        confidence=0.88,
        bbox=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2),
        track_id=track_id,
    )


def test_intrusion_loitering_and_duplicate_suppression() -> None:
    svc = ZoneAnalyticsService(default_cooldown_seconds=10.0)
    svc.set_camera_zones(
        "cam-1",
        [
            ZoneRule(
                id=1,
                camera_id="cam-1",
                name="Restricted Yard",
                zone_type="intrusion",
                points=[(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)],
                loitering_seconds=5.0,
            )
        ],
    )

    # Frame 1: outside zone -> no alerts
    assert svc.evaluate("cam-1", [_det(10, 10, 50, 50, track_id=7)], 1000, 1000, now=1.0) == []

    # Frame 2: inside zone -> intrusion alert
    alerts = svc.evaluate("cam-1", [_det(400, 400, 500, 500, track_id=7)], 1000, 1000, now=2.0)
    assert [a.alert_type for a in alerts] == ["intrusion"]

    # Frame 3 (t=4.0, within 10s cooldown): intrusion suppressed, not loitering yet
    assert svc.evaluate("cam-1", [_det(400, 400, 500, 500, track_id=7)], 1000, 1000, now=4.0) == []

    # Frame 4 (t=8.0, >5s dwell): loitering alert triggers
    alerts = svc.evaluate("cam-1", [_det(400, 400, 500, 500, track_id=7)], 1000, 1000, now=8.0)
    assert [a.alert_type for a in alerts] == ["loitering"]


def test_virtual_line_crossing_entry_and_exit() -> None:
    svc = ZoneAnalyticsService(default_cooldown_seconds=0.0)
    svc.set_camera_zones(
        "cam-2",
        [
            ZoneRule(
                id=2,
                camera_id="cam-2",
                name="Front Gate",
                zone_type="line",
                points=[(0.0, 0.5), (1.0, 0.5)],
            )
        ],
    )

    # Start above line (y=0.3) -> cross to below line (y=0.7) => entry
    assert svc.evaluate("cam-2", [_det(450, 200, 550, 300, track_id=3)], 1000, 1000, now=1.0) == []
    entry_alerts = svc.evaluate("cam-2", [_det(450, 600, 550, 700, track_id=3)], 1000, 1000, now=2.0)
    assert [a.alert_type for a in entry_alerts] == ["line_entry"]

    # Cross back above line (y=0.3) => exit
    exit_alerts = svc.evaluate("cam-2", [_det(450, 200, 550, 300, track_id=3)], 1000, 1000, now=3.0)
    assert [a.alert_type for a in exit_alerts] == ["line_exit"]


def test_zones_api_crud() -> None:
    with TestClient(app) as client:
        login = client.post("/api/auth/login", data={"username": "admin", "password": "admin123"})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        created = client.post(
            "/api/zones",
            headers=headers,
            json={
                "camera_id": "cam-1",
                "name": "Driveway Line",
                "zone_type": "line",
                "points": [[0.1, 0.5], [0.9, 0.5]],
                "loitering_seconds": 15.0,
            },
        )
        assert created.status_code == 201, created.text
        zone_id = created.json()["id"]

        listed = client.get("/api/zones?camera_id=cam-1", headers=headers)
        assert listed.status_code == 200
        assert any(z["id"] == zone_id for z in listed.json())

        deleted = client.delete(f"/api/zones/{zone_id}", headers=headers)
        assert deleted.status_code == 204
