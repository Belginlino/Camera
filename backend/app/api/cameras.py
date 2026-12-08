"""Multi-camera management, configuration, discovery, and live snapshot endpoints."""

from __future__ import annotations

import json
from typing import Annotated

import cv2
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.core.config import DATA_DIR, DVRConfig

from app.core.security import get_current_user, get_current_user_optional_query, require_roles
from app.db.models import Camera, CameraStreamConfig, SystemLog, User
from app.db.session import get_db
from app.models.camera import ConnectionStatus, StreamProfile
from app.services.camera_profiles import CAMERA_BRANDS
from app.services.camera_registry import CameraRegistry
from app.services.network_scanner import scan_lan_cameras
from app.services.surveillance_engine import SurveillanceEngine

router = APIRouter(prefix="/api/cameras", tags=["cameras"])


class CameraResponse(BaseModel):
    id: str
    name: str
    location: str
    channel: int
    stream_profile: StreamProfile
    rtsp_channel_code: str
    enabled: bool
    ai_enabled: bool
    motion_sensitivity: float
    fps_limit: int
    status: ConnectionStatus
    fps: float
    width: int
    height: int
    frames_received: int
    reconnect_count: int
    last_error: str | None = None


class CameraUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    location: str | None = Field(default=None, max_length=120)
    stream_profile: StreamProfile | None = None
    enabled: bool | None = None
    ai_enabled: bool | None = None
    motion_sensitivity: float | None = Field(default=None, ge=0.0, le=1.0)
    fps_limit: int | None = Field(default=None, ge=1, le=30)


class CameraCreateRequest(BaseModel):
    id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=1, max_length=100)
    location: str = Field(default="Unassigned", max_length=120)
    channel: int = Field(..., ge=1, le=8)
    stream_profile: StreamProfile = StreamProfile.SUB
    enabled: bool = True
    ai_enabled: bool = True
    motion_sensitivity: float = Field(default=0.5, ge=0.0, le=1.0)
    fps_limit: int = Field(default=10, ge=1, le=30)


def _get_engine(request: Request) -> SurveillanceEngine:
    return request.app.state.engine


def _to_response(cam: Camera, runtime_map: dict) -> CameraResponse:
    sc = cam.stream_config
    profile = StreamProfile(sc.stream_profile) if sc else StreamProfile.SUB
    code = sc.rtsp_channel_code if sc else f"{cam.channel}{'01' if profile == StreamProfile.MAIN else '02'}"
    fps_limit = sc.fps_limit if sc else 10
    rt = runtime_map.get(cam.id)
    return CameraResponse(
        id=cam.id,
        name=cam.name,
        location=cam.location,
        channel=cam.channel,
        stream_profile=profile,
        rtsp_channel_code=code,
        enabled=cam.enabled,
        ai_enabled=cam.ai_enabled,
        motion_sensitivity=cam.motion_sensitivity,
        fps_limit=fps_limit,
        status=rt.status if rt else (ConnectionStatus.DISCONNECTED if cam.enabled else ConnectionStatus.DISABLED),
        fps=rt.fps if rt else 0.0,
        width=rt.width if rt else 0,
        height=rt.height if rt else 0,
        frames_received=rt.frames_received if rt else 0,
        reconnect_count=rt.reconnect_count if rt else 0,
        last_error=rt.last_error if rt else None,
    )


@router.get("", response_model=list[CameraResponse])
def list_cameras(
    request: Request,
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[CameraResponse]:
    """List all configured cameras with live runtime connection status."""
    engine = _get_engine(request)
    runtime_map = {st.camera_id: st for st in engine.stream_manager.get_all_states()}
    rows = db.query(Camera).options(joinedload(Camera.stream_config)).order_by(Camera.channel).all()
    return [_to_response(c, runtime_map) for c in rows]


@router.post("", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(
    payload: CameraCreateRequest,
    request: Request,
    _: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: Annotated[Session, Depends(get_db)],
) -> CameraResponse:
    """Register a new DVR camera channel (1..8)."""
    if db.query(Camera).filter((Camera.id == payload.id) | (Camera.channel == payload.channel)).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Camera ID or DVR channel already exists.",
        )

    cam = Camera(
        id=payload.id,
        name=payload.name,
        location=payload.location,
        channel=payload.channel,
        enabled=payload.enabled,
        ai_enabled=payload.ai_enabled,
        motion_sensitivity=payload.motion_sensitivity,
    )
    db.add(cam)
    db.flush()
    suffix = "01" if payload.stream_profile == StreamProfile.MAIN else "02"
    db.add(
        CameraStreamConfig(
            camera_id=cam.id,
            stream_profile=payload.stream_profile.value,
            rtsp_channel_code=f"{payload.channel}{suffix}",
            fps_limit=payload.fps_limit,
        )
    )
    db.add(SystemLog(level="INFO", source="cameras", message=f"Added camera {cam.id} (CH {cam.channel})."))
    db.commit()
    db.refresh(cam)

    engine = _get_engine(request)
    engine.reload_cameras_from_db(db)
    runtime_map = {st.camera_id: st for st in engine.stream_manager.get_all_states()}
    return _to_response(cam, runtime_map)


@router.patch("/{camera_id}", response_model=CameraResponse)
def update_camera(
    camera_id: str,
    payload: CameraUpdateRequest,
    request: Request,
    _: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: Annotated[Session, Depends(get_db)],
) -> CameraResponse:
    """Update camera configuration (name, location, main/sub stream, enabled, AI, sensitivity)."""
    cam = db.query(Camera).options(joinedload(Camera.stream_config)).filter(Camera.id == camera_id).first()
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found.")

    if payload.name is not None:
        cam.name = payload.name
    if payload.location is not None:
        cam.location = payload.location
    if payload.enabled is not None:
        cam.enabled = payload.enabled
    if payload.ai_enabled is not None:
        cam.ai_enabled = payload.ai_enabled
    if payload.motion_sensitivity is not None:
        cam.motion_sensitivity = payload.motion_sensitivity

    if cam.stream_config is None:
        cam.stream_config = CameraStreamConfig(
            camera_id=cam.id,
            stream_profile="sub",
            rtsp_channel_code=f"{cam.channel}02",
        )
    if payload.stream_profile is not None:
        cam.stream_config.stream_profile = payload.stream_profile.value
        suffix = "01" if payload.stream_profile == StreamProfile.MAIN else "02"
        cam.stream_config.rtsp_channel_code = f"{cam.channel}{suffix}"
    if payload.fps_limit is not None:
        cam.stream_config.fps_limit = payload.fps_limit

    db.commit()
    db.refresh(cam)

    engine = _get_engine(request)
    # Restart worker if stream profile or fps_limit changed
    if payload.stream_profile is not None or payload.fps_limit is not None:
        engine.stream_manager.stop_camera(camera_id)
    engine.reload_cameras_from_db(db)
    runtime_map = {st.camera_id: st for st in engine.stream_manager.get_all_states()}
    return _to_response(cam, runtime_map)


@router.post("/{camera_id}/reconnect")
def reconnect_camera(
    camera_id: str,
    request: Request,
    _: Annotated[User, Depends(require_roles("admin", "operator"))],
) -> dict[str, str]:
    """Trigger immediate RTSP reconnection for a camera."""
    engine = _get_engine(request)
    ok = engine.stream_manager.reconnect_camera(camera_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Active camera worker not found.")
    return {"status": "reconnecting", "camera_id": camera_id}


@router.post("/discover")
def discover_dvr_channels(
    request: Request,
    _: Annotated[User, Depends(require_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Probe DVR channels 1..8 and register any newly discovered cameras."""
    engine = _get_engine(request)
    registry = CameraRegistry()
    registry.load()
    discovered = registry.discover_channels(engine.dvr_config)
    added = 0
    for cfg in discovered:
        if db.query(Camera).filter(Camera.channel == cfg.channel).first() is None:
            cam = Camera(
                id=cfg.id,
                name=cfg.name,
                location=cfg.location,
                channel=cfg.channel,
                enabled=cfg.enabled,
                ai_enabled=cfg.ai_enabled,
                motion_sensitivity=cfg.motion_sensitivity,
            )
            db.add(cam)
            db.flush()
            db.add(
                CameraStreamConfig(
                    camera_id=cam.id,
                    stream_profile=cfg.stream_profile.value,
                    rtsp_channel_code=cfg.rtsp_channel_code,
                    fps_limit=min(cfg.fps_limit, 10),
                )
            )
            added += 1
    db.commit()
    engine.reload_cameras_from_db(db)
    return {"discovered_channels": len(discovered), "newly_registered": added}


@router.get("/{camera_id}/snapshot")
def get_live_snapshot(
    camera_id: str,
    request: Request,
    _: Annotated[User, Depends(get_current_user_optional_query)],
) -> Response:
    """Return latest JPEG frame for a camera (for fallback preview / thumbnails)."""
    engine = _get_engine(request)
    pkt = engine.stream_manager.get_latest_frame(camera_id)
    if pkt is None:
        raise HTTPException(status_code=404, detail="No live frame available yet.")
    ok, buf = cv2.imencode(".jpg", pkt.frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to encode JPEG frame.")
    return Response(content=buf.tobytes(), media_type="image/jpeg")


class DVRConfigPayload(BaseModel):
    brand: str = Field(default="hikvision", max_length=32)
    ip: str = Field(..., min_length=1, max_length=120)
    rtsp_port: int = Field(default=554, ge=1, le=65535)
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(default="", max_length=128)


@router.get("/brands")
def list_supported_brands(
    _: Annotated[User, Depends(get_current_user)],
) -> list[dict[str, str]]:
    return [{"id": k, "label": v["label"]} for k, v in CAMERA_BRANDS.items()]


@router.post("/scan-network")
def scan_network_for_cameras(
    _: Annotated[User, Depends(require_roles("admin", "operator"))],
) -> list[dict]:
    """Auto-detect IP cameras & DVRs listening on RTSP port 554 on the local network."""
    return scan_lan_cameras()


@router.get("/dvr-config/current")
def get_dvr_config(
    request: Request,
    _: Annotated[User, Depends(require_roles("admin", "operator"))],
) -> dict:
    engine = _get_engine(request)
    cfg = engine.dvr_config
    return {
        "ip": cfg.ip,
        "rtsp_port": cfg.rtsp_port,
        "username": cfg.username,
        "has_password": bool(cfg.password),
    }


@router.post("/dvr-config/save")
def save_dvr_config(
    payload: DVRConfigPayload,
    request: Request,
    _: Annotated[User, Depends(require_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    engine = _get_engine(request)
    dvr_json = DATA_DIR / "config" / "dvr.json"
    dvr_json.parent.mkdir(parents=True, exist_ok=True)
    new_password = payload.password if payload.password else engine.dvr_config.password
    dvr_json.write_text(
        json.dumps(
            {
                "ip": payload.ip.strip(),
                "rtsp_port": payload.rtsp_port,
                "username": payload.username.strip(),
                "password": new_password,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    new_cfg = DVRConfig.from_env()
    engine.dvr_config = new_cfg
    engine.stream_manager._dvr_config = new_cfg
    engine.stream_manager.stop_all()
    engine.reload_cameras_from_db(db)
    return {"status": "saved", "ip": new_cfg.ip}
