"""Authenticated WebSocket endpoints for live camera frames and real-time events."""

from __future__ import annotations

import asyncio
import logging
import os

import cv2
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect, status

from app.core.security import decode_token
from app.services.surveillance_engine import SurveillanceEngine

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])


def _authenticate_ws(token: str | None) -> dict | None:
    if os.getenv("SENTINEL_DISABLE_LOGIN", "0") == "1":
        return {"sub": "1", "role": "admin"}
    if not token:
        return None
    try:
        return decode_token(token)
    except HTTPException:
        return None


@router.websocket("/ws/cameras/{camera_id}")
async def ws_camera_stream(
    websocket: WebSocket,
    camera_id: str,
    token: str | None = Query(default=None),
    fps: int = Query(default=15, ge=1, le=30),
    overlay: bool = Query(default=True),
    max_width: int = Query(default=0, ge=0, le=1920),
) -> None:
    """Stream live JPEG frames for a single camera over an authenticated WebSocket."""
    if _authenticate_ws(token) is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    engine: SurveillanceEngine = websocket.app.state.engine
    interval = 1.0 / float(fps)
    last_sent_ts = 0.0

    try:
        while True:
            t0 = asyncio.get_running_loop().time()
            pkt = engine.stream_manager.get_latest_frame(camera_id)
            if pkt is not None and pkt.captured_at > last_sent_ts:
                last_sent_ts = pkt.captured_at
                frame_to_encode = pkt.frame
                if overlay:
                    dets, mots = engine.get_latest_overlay(camera_id)
                    if dets or mots:
                        frame_to_encode = engine.snapshots.annotate_frame(
                            pkt.frame, detections=dets, motion_regions=mots
                        )
                if max_width > 0 and frame_to_encode.shape[1] > max_width:
                    scale = max_width / float(frame_to_encode.shape[1])
                    new_h = max(1, int(frame_to_encode.shape[0] * scale))
                    frame_to_encode = cv2.resize(
                        frame_to_encode, (max_width, new_h), interpolation=cv2.INTER_AREA
                    )
                ok, buf = await asyncio.to_thread(
                    cv2.imencode,
                    ".jpg",
                    frame_to_encode,
                    [cv2.IMWRITE_JPEG_QUALITY, 72],
                )
                if ok:
                    await websocket.send_bytes(buf.tobytes())
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(0.005, interval - elapsed))
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WebSocket camera stream closed (%s): %s", camera_id, exc)


@router.websocket("/ws/events")
async def ws_events_stream(
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Push real-time AI detections, motion events, and notifications to clients."""
    if _authenticate_ws(token) is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    engine: SurveillanceEngine = websocket.app.state.engine
    queue = engine.broadcaster.subscribe()

    try:
        while True:
            try:
                payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                await websocket.send_json(payload)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    finally:
        engine.broadcaster.unsubscribe(queue)
