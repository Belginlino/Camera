"""Recording timeline, MP4 playback/export, and storage monitoring API."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import get_current_user, get_current_user_optional_query, require_roles
from app.db.models import RecordingSegment, User
from app.db.session import get_db
from app.services.recording_service import RecordingService

router = APIRouter(prefix="/api/recordings", tags=["recordings"])
_recording_service = RecordingService()


class RecordingResponse(BaseModel):
    id: int
    camera_id: str
    recording_type: str
    duration_seconds: float
    file_size_bytes: int
    started_at: datetime
    ended_at: datetime | None = None


@router.get("", response_model=list[RecordingResponse])
def list_recordings(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    camera_id: str | None = None,
    recording_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[RecordingResponse]:
    q = db.query(RecordingSegment)
    if camera_id:
        q = q.filter(RecordingSegment.camera_id == camera_id)
    if recording_type:
        q = q.filter(RecordingSegment.recording_type == recording_type)
    rows = q.order_by(RecordingSegment.started_at.desc()).limit(limit).all()
    return [
        RecordingResponse(
            id=r.id,
            camera_id=r.camera_id,
            recording_type=r.recording_type,
            duration_seconds=r.duration_seconds,
            file_size_bytes=r.file_size_bytes,
            started_at=r.started_at,
            ended_at=r.ended_at,
        )
        for r in rows
    ]


@router.get("/storage")
def get_storage_usage(
    _: Annotated[User, Depends(get_current_user)],
) -> dict[str, float | int]:
    return _recording_service.get_storage_usage()


@router.get("/{recording_id}/stream")
def stream_or_export_recording(
    recording_id: int,
    _: Annotated[User, Depends(get_current_user_optional_query)],
    db: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    rec = db.query(RecordingSegment).filter(RecordingSegment.id == recording_id).first()
    if rec is None:
        raise HTTPException(status_code=404, detail="Recording not found.")
    path = Path(rec.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Recording file missing on disk.")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@router.post("/cleanup")
def cleanup_recordings(
    _: Annotated[User, Depends(require_roles("admin"))],
    retention_days: int = Query(default=30, ge=1, le=365),
) -> dict[str, int]:
    deleted = _recording_service.cleanup_older_than(retention_days)
    return {"deleted_recordings": deleted, "retention_days": retention_days}
