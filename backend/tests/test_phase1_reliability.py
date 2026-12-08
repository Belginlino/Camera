"""Phase 1 unit & API tests for reliability, metrics, and WebSocket pub/sub."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import DVRConfig  # noqa: E402
from app.main import app  # noqa: E402
from app.models.camera import CameraConfig  # noqa: E402
from app.services.rtsp_manager import RTSPStreamManager  # noqa: E402
from app.services.surveillance_engine import EventBroadcaster  # noqa: E402


def test_system_metrics_includes_cpu_ram_gpu() -> None:
    cfg = DVRConfig.from_env()
    mgr = RTSPStreamManager(dvr_config=cfg)
    metrics = mgr.get_system_metrics()
    assert "process_cpu_percent" in metrics
    assert "process_ram_mb" in metrics
    assert "system_cpu_percent" in metrics
    assert "system_ram_percent" in metrics
    assert "gpu_available" in metrics
    assert isinstance(metrics["gpu_available"], bool)


def test_duplicate_channel_prevented() -> None:
    cfg = DVRConfig.from_env()
    mgr = RTSPStreamManager(dvr_config=cfg)
    cam1 = CameraConfig(id="test-a", name="A", channel=1, enabled=True)
    cam2 = CameraConfig(id="test-b", name="B", channel=1, enabled=True)
    try:
        mgr.start_camera(cam1)
        raised = False
        try:
            mgr.start_camera(cam2)
        except ValueError:
            raised = True
        assert raised, "Expected ValueError when starting duplicate DVR channel"
    finally:
        mgr.stop_all()


def test_event_broadcaster_pub_sub() -> None:
    broadcaster = EventBroadcaster()
    loop = asyncio.new_event_loop()
    try:
        broadcaster.bind_loop(loop)
        q = broadcaster.subscribe()
        broadcaster.publish_from_thread({"type": "ping"})
        loop.run_until_complete(asyncio.sleep(0.05))
        assert not q.empty()
        assert q.get_nowait() == {"type": "ping"}
        broadcaster.unsubscribe(q)
    finally:
        loop.close()


def test_health_and_auth_metrics_endpoint() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/analytics/system").status_code == 401
        login = client.post("/api/auth/login", data={"username": "admin", "password": "admin123"})
        assert login.status_code == 200
        token = login.json()["access_token"]
        sys_res = client.get(
            "/api/analytics/system", headers={"Authorization": f"Bearer {token}"}
        )
        assert sys_res.status_code == 200
        data = sys_res.json()
        assert "gpu_available" in data
        assert "process_ram_mb" in data
