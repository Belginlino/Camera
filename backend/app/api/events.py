"""Event management, search/filtering, snapshot retrieval, and RBAC deletion."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.security import get_current_user, get_current_user_optional_query, require_roles
from app.db.models import DetectionEvent, EventSnapshot, MotionEvent, User
from app.db.session import get_db

router = APIRouter(prefix="/api/events", tags=["events"])


class DetectionEventResponse(BaseModel):
    id: int
    camera_id: str
    camera_name: str
    label: str
    confidence: float
    bbox: dict
    severity: str
    inference_ms: float
    detected_at: datetime
    snapshot_id: int | None = None


class MotionEventResponse(BaseModel):
    id: int
    camera_id: str
    camera_name: str
    motion_score: float
    region_count: int
    severity: str
    detected_at: datetime
    snapshot_id: int | None = None


@router.get("/detections", response_model=list[DetectionEventResponse])
def list_detection_events(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    camera_id: str | None = None,
    label: str | None = None,
    severity: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[DetectionEventResponse]:
    """List AI object detection events with optional camera, label, and severity filters."""
    q = db.query(DetectionEvent).options(
        joinedload(DetectionEvent.camera), joinedload(DetectionEvent.snapshots)
    )
    if camera_id:
        q = q.filter(DetectionEvent.camera_id == camera_id)
    if label:
        q = q.filter(DetectionEvent.label == label)
    if severity:
        q = q.filter(DetectionEvent.severity == severity)

    rows = q.order_by(DetectionEvent.detected_at.desc()).offset(offset).limit(limit).all()
    return [
        DetectionEventResponse(
            id=ev.id,
            camera_id=ev.camera_id,
            camera_name=ev.camera.name if ev.camera else ev.camera_id,
            label=ev.label,
            confidence=ev.confidence,
            bbox=json.loads(ev.bbox_json) if ev.bbox_json else {},
            severity=ev.severity,
            inference_ms=ev.inference_ms,
            detected_at=ev.detected_at,
            snapshot_id=ev.snapshots[0].id if ev.snapshots else None,
        )
        for ev in rows
    ]


@router.get("/motion", response_model=list[MotionEventResponse])
def list_motion_events(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    camera_id: str | None = None,
    severity: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[MotionEventResponse]:
    """List OpenCV motion events with optional camera and severity filters."""
    q = db.query(MotionEvent).options(
        joinedload(MotionEvent.camera), joinedload(MotionEvent.snapshots)
    )
    if camera_id:
        q = q.filter(MotionEvent.camera_id == camera_id)
    if severity:
        q = q.filter(MotionEvent.severity == severity)

    rows = q.order_by(MotionEvent.detected_at.desc()).offset(offset).limit(limit).all()
    return [
        MotionEventResponse(
            id=ev.id,
            camera_id=ev.camera_id,
            camera_name=ev.camera.name if ev.camera else ev.camera_id,
            motion_score=ev.motion_score,
            region_count=ev.region_count,
            severity=ev.severity,
            detected_at=ev.detected_at,
            snapshot_id=ev.snapshots[0].id if ev.snapshots else None,
        )
        for ev in rows
    ]


@router.get("/snapshots/{snapshot_id}")
def get_event_snapshot(
    snapshot_id: int,
    _: Annotated[User, Depends(get_current_user_optional_query)],
    db: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    """Serve a stored JPEG event snapshot (authenticated)."""
    snap = db.query(EventSnapshot).filter(EventSnapshot.id == snapshot_id).first()
    if snap is None:
        raise HTTPException(status_code=404, detail="Snapshot not found.")
    path = Path(snap.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Snapshot file missing on disk.")
    return FileResponse(path, media_type="image/jpeg")


@router.delete("/{kind}/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    kind: Literal["detection", "motion"],
    event_id: int,
    _: Annotated[User, Depends(require_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Delete an event (admin role required)."""
    model = DetectionEvent if kind == "detection" else MotionEvent
    ev = db.query(model).filter(model.id == event_id).first()
    if ev is None:
        raise HTTPException(status_code=404, detail="Event not found.")
    db.delete(ev)
    db.commit()
