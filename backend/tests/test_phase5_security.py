"""Phase 5 security tests: RBAC enforcement, WebSocket auth, unauthenticated blocks."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def test_unauthenticated_media_and_ws_blocked() -> None:
    with TestClient(app) as client:
        assert client.get("/api/events/snapshots/1").status_code == 401
        assert client.get("/api/recordings/1/stream").status_code == 401
        assert client.get("/api/settings/logs").status_code == 401

        try:
            with client.websocket_connect("/ws/events"):
                assert False, "Expected WebSocketDisconnect without token"
        except WebSocketDisconnect as exc:
            assert exc.code == 1008
