"""User settings, retention policy cleanup, and system logs API."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.db.models import SystemLog, User, UserSetting
from app.db.session import get_db
from app.services.surveillance_engine import SurveillanceEngine

router = APIRouter(prefix="/api/settings", tags=["settings"])


class UserSettingsResponse(BaseModel):
    browser_notifications_enabled: bool
    retention_days: int
    default_grid_layout: str
    ai_confidence_threshold: float


class UserSettingsUpdate(BaseModel):
    browser_notifications_enabled: bool | None = None
    retention_days: int | None = Field(default=None, ge=1, le=365)
    default_grid_layout: str | None = Field(default=None, pattern=r"^(1x1|1x2|2x2|2x4)$")
    ai_confidence_threshold: float | None = Field(default=None, ge=0.1, le=0.95)


class SystemLogResponse(BaseModel):
    id: int
    level: str
    source: str
    message: str
    created_at: datetime


@router.get("", response_model=UserSettingsResponse)
def get_settings(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserSettingsResponse:
    setting = db.query(UserSetting).filter(UserSetting.user_id == current_user.id).first()
    if setting is None:
        setting = UserSetting(user_id=current_user.id)
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return UserSettingsResponse(
        browser_notifications_enabled=setting.browser_notifications_enabled,
        retention_days=setting.retention_days,
        default_grid_layout=setting.default_grid_layout,
        ai_confidence_threshold=setting.ai_confidence_threshold,
    )


@router.patch("", response_model=UserSettingsResponse)
def update_settings(
    payload: UserSettingsUpdate,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserSettingsResponse:
    setting = db.query(UserSetting).filter(UserSetting.user_id == current_user.id).first()
    if setting is None:
        setting = UserSetting(user_id=current_user.id)
        db.add(setting)
        db.flush()

    if payload.browser_notifications_enabled is not None:
        setting.browser_notifications_enabled = payload.browser_notifications_enabled
    if payload.retention_days is not None:
        setting.retention_days = payload.retention_days
    if payload.default_grid_layout is not None:
        setting.default_grid_layout = payload.default_grid_layout
    if payload.ai_confidence_threshold is not None:
        setting.ai_confidence_threshold = payload.ai_confidence_threshold
        engine: SurveillanceEngine = request.app.state.engine
        engine.ai_detector._confidence_threshold = payload.ai_confidence_threshold

    db.commit()
    db.refresh(setting)
    return UserSettingsResponse(
        browser_notifications_enabled=setting.browser_notifications_enabled,
        retention_days=setting.retention_days,
        default_grid_layout=setting.default_grid_layout,
        ai_confidence_threshold=setting.ai_confidence_threshold,
    )


@router.post("/cleanup")
def run_retention_cleanup(
    request: Request,
    current_user: Annotated[User, Depends(require_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, int]:
    """Delete expired event snapshots based on retention_days setting."""
    setting = db.query(UserSetting).filter(UserSetting.user_id == current_user.id).first()
    days = setting.retention_days if setting else 30
    engine: SurveillanceEngine = request.app.state.engine
    deleted = engine.snapshots.cleanup_older_than(days)
    db.add(
        SystemLog(
            level="INFO",
            source="retention",
            message=f"Deleted {deleted} snapshot(s) older than {days} days.",
        )
    )
    db.commit()
    return {"deleted_snapshots": deleted, "retention_days": days}


@router.get("/logs", response_model=list[SystemLogResponse])
def list_system_logs(
    _: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=100, ge=1, le=500),
) -> list[SystemLogResponse]:
    rows = db.query(SystemLog).order_by(SystemLog.created_at.desc()).limit(limit).all()
    return [
        SystemLogResponse(
            id=r.id,
            level=r.level,
            source=r.source,
            message=r.message,
            created_at=r.created_at,
        )
        for r in rows
    ]
