"""Analytics and system telemetry endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import Camera, DetectionEvent, MotionEvent, User
from app.db.session import get_db
from app.services.surveillance_engine import SurveillanceEngine

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
def analytics_summary(
    request: Request,
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Aggregate detection, motion, per-camera, and most-active-camera statistics."""
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    total_detections = db.query(func.count(DetectionEvent.id)).scalar() or 0
    total_motion = db.query(func.count(MotionEvent.id)).scalar() or 0
    person_detections = (
        db.query(func.count(DetectionEvent.id))
        .filter(DetectionEvent.label == "person")
        .scalar()
        or 0
    )

    daily_events = (
        (db.query(func.count(DetectionEvent.id)).filter(DetectionEvent.detected_at >= day_ago).scalar() or 0)
        + (db.query(func.count(MotionEvent.id)).filter(MotionEvent.detected_at >= day_ago).scalar() or 0)
    )
    weekly_events = (
        (db.query(func.count(DetectionEvent.id)).filter(DetectionEvent.detected_at >= week_ago).scalar() or 0)
        + (db.query(func.count(MotionEvent.id)).filter(MotionEvent.detected_at >= week_ago).scalar() or 0)
    )
    monthly_events = (
        (db.query(func.count(DetectionEvent.id)).filter(DetectionEvent.detected_at >= month_ago).scalar() or 0)
        + (db.query(func.count(MotionEvent.id)).filter(MotionEvent.detected_at >= month_ago).scalar() or 0)
    )

    # Camera-wise breakdown
    cameras = db.query(Camera).order_by(Camera.channel).all()
    det_counts = dict(
        db.query(DetectionEvent.camera_id, func.count(DetectionEvent.id))
        .group_by(DetectionEvent.camera_id)
        .all()
    )
    mot_counts = dict(
        db.query(MotionEvent.camera_id, func.count(MotionEvent.id))
        .group_by(MotionEvent.camera_id)
        .all()
    )
    class_counts = dict(
        db.query(DetectionEvent.label, func.count(DetectionEvent.id))
        .group_by(DetectionEvent.label)
        .all()
    )

    camera_activity = []
    most_active = None
    max_total = -1
    for cam in cameras:
        d_c = det_counts.get(cam.id, 0)
        m_c = mot_counts.get(cam.id, 0)
        total = d_c + m_c
        camera_activity.append(
            {
                "camera_id": cam.id,
                "name": cam.name,
                "detections": d_c,
                "motion": m_c,
                "total": total,
            }
        )
        if total > max_total:
            max_total = total
            most_active = {"camera_id": cam.id, "name": cam.name, "total": total}

    engine: SurveillanceEngine = request.app.state.engine
    states = engine.stream_manager.get_all_states()
    connected_count = sum(1 for s in states if s.status.value == "connected")

    return {
        "total_detections": total_detections,
        "person_detections": person_detections,
        "total_motion_events": total_motion,
        "daily_events": daily_events,
        "weekly_events": weekly_events,
        "monthly_events": monthly_events,
        "most_active_camera": most_active,
        "camera_activity": camera_activity,
        "detections_by_class": [
            {"label": lbl, "count": cnt} for lbl, cnt in sorted(class_counts.items())
        ],
        "cameras_total": len(cameras),
        "cameras_connected": connected_count,
    }


@router.get("/activity")
def analytics_activity(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    days: int = 7,
) -> list[dict]:
    """Return daily detection and motion counts for the past N days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 30)))
    det_rows = (
        db.query(DetectionEvent.detected_at)
        .filter(DetectionEvent.detected_at >= cutoff)
        .all()
    )
    mot_rows = (
        db.query(MotionEvent.detected_at)
        .filter(MotionEvent.detected_at >= cutoff)
        .all()
    )

    buckets: dict[str, dict[str, int]] = {}
    today = datetime.now(timezone.utc).date()
    for offset in range(days - 1, -1, -1):
        d_str = (today - timedelta(days=offset)).isoformat()
        buckets[d_str] = {"detections": 0, "motion": 0}

    for (ts,) in det_rows:
        key = ts.date().isoformat()
        if key in buckets:
            buckets[key]["detections"] += 1
    for (ts,) in mot_rows:
        key = ts.date().isoformat()
        if key in buckets:
            buckets[key]["motion"] += 1

    return [{"date": day, **counts} for day, counts in buckets.items()]


@router.get("/system")
def system_metrics(
    request: Request,
    _: Annotated[User, Depends(get_current_user)],
) -> dict[str, float | bool | str | None]:
    """Return live CPU, RAM, and GPU metrics for the surveillance backend."""
    engine: SurveillanceEngine = request.app.state.engine
    return engine.stream_manager.get_system_metrics()
