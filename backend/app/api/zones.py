"""Camera intrusion zone and virtual line crossing configuration API."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.db.models import Camera, CameraZone, User
from app.db.session import get_db
from app.services.surveillance_engine import SurveillanceEngine

router = APIRouter(prefix="/api/zones", tags=["zones"])


class ZoneCreateRequest(BaseModel):
    camera_id: str
    name: str = Field(..., min_length=1, max_length=80)
    zone_type: Literal["intrusion", "line"]
    points: list[tuple[float, float]] = Field(..., min_length=2, max_length=20)
    loitering_seconds: float = Field(default=15.0, ge=2.0, le=600.0)
    enabled: bool = True


class ZoneResponse(BaseModel):
    id: int
    camera_id: str
    name: str
    zone_type: str
    points: list[list[float]]
    loitering_seconds: float
    enabled: bool
    entry_count: int
    exit_count: int


@router.get("", response_model=list[ZoneResponse])
def list_zones(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    camera_id: str | None = None,
) -> list[ZoneResponse]:
    q = db.query(CameraZone)
    if camera_id:
        q = q.filter(CameraZone.camera_id == camera_id)
    rows = q.order_by(CameraZone.id).all()
    return [
        ZoneResponse(
            id=z.id,
            camera_id=z.camera_id,
            name=z.name,
            zone_type=z.zone_type,
            points=json.loads(z.points_json),
            loitering_seconds=z.loitering_seconds,
            enabled=z.enabled,
            entry_count=z.entry_count,
            exit_count=z.exit_count,
        )
        for z in rows
    ]


@router.post("", response_model=ZoneResponse, status_code=status.HTTP_201_CREATED)
def create_zone(
    payload: ZoneCreateRequest,
    request: Request,
    _: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: Annotated[Session, Depends(get_db)],
) -> ZoneResponse:
    if db.query(Camera).filter(Camera.id == payload.camera_id).first() is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    if payload.zone_type == "intrusion" and len(payload.points) < 3:
        raise HTTPException(status_code=422, detail="Intrusion zone requires at least 3 points.")

    zone = CameraZone(
        camera_id=payload.camera_id,
        name=payload.name,
        zone_type=payload.zone_type,
        points_json=json.dumps(payload.points),
        loitering_seconds=payload.loitering_seconds,
        enabled=payload.enabled,
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)

    engine: SurveillanceEngine = request.app.state.engine
    engine.reload_zones_from_db(db)

    return ZoneResponse(
        id=zone.id,
        camera_id=zone.camera_id,
        name=zone.name,
        zone_type=zone.zone_type,
        points=json.loads(zone.points_json),
        loitering_seconds=zone.loitering_seconds,
        enabled=zone.enabled,
        entry_count=zone.entry_count,
        exit_count=zone.exit_count,
    )


@router.delete("/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(
    zone_id: int,
    request: Request,
    _: Annotated[User, Depends(require_roles("admin", "operator"))],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    zone = db.query(CameraZone).filter(CameraZone.id == zone_id).first()
    if zone is None:
        raise HTTPException(status_code=404, detail="Zone not found.")
    db.delete(zone)
    db.commit()
    engine: SurveillanceEngine = request.app.state.engine
    engine.reload_zones_from_db(db)
