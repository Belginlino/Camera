"""Database initialization, RBAC role seeding, and camera registry sync."""

from __future__ import annotations

import json
import logging
import secrets

from sqlalchemy.orm import Session

from app.core.config import AppSettings
from app.core.security import hash_password
from app.db.models import (
    Camera,
    CameraStreamConfig,
    Role,
    SystemLog,
    User,
    UserSetting,
)
from app.services.camera_registry import CameraRegistry

logger = logging.getLogger(__name__)

DEFAULT_ROLES: list[tuple[str, str, list[str]]] = [
    (
        "admin",
        "Full system administration, camera configuration, and event deletion",
        ["cameras:read", "cameras:write", "events:read", "events:delete", "settings:write", "users:manage"],
    ),
    (
        "operator",
        "Live monitoring, camera reconnects, and event review",
        ["cameras:read", "cameras:write", "events:read", "settings:read"],
    ),
    (
        "viewer",
        "Read-only live monitoring and event viewing",
        ["cameras:read", "events:read"],
    ),
]


def seed_database(db: Session, settings: AppSettings | None = None) -> None:
    """Seed default RBAC roles, initial admin user (if empty), and sync cameras.json."""
    cfg = settings or AppSettings.from_env()

    # 1. Seed roles
    role_map: dict[str, Role] = {}
    for name, desc, perms in DEFAULT_ROLES:
        role = db.query(Role).filter(Role.name == name).first()
        if role is None:
            role = Role(name=name, description=desc, permissions_json=json.dumps(perms))
            db.add(role)
            db.flush()
        role_map[name] = role

    # 2. Seed initial admin user if no users exist yet
    if db.query(User).count() == 0:
        password = cfg.admin_default_password
        generated = False
        if not password or password == "change_me_on_first_login":
            password = secrets.token_urlsafe(12)
            generated = True

        admin_user = User(
            username=cfg.admin_default_username or "admin",
            email="admin@local.surveillance",
            password_hash=hash_password(password),
            role_id=role_map["admin"].id,
            is_active=True,
        )
        db.add(admin_user)
        db.flush()
        db.add(UserSetting(user_id=admin_user.id))

        if generated:
            logger.warning(
                "Created initial admin user '%s' with generated one-time password: %s "
                "(set ADMIN_DEFAULT_PASSWORD in .env to control this).",
                admin_user.username,
                password,
            )
        else:
            logger.info("Created initial admin user '%s' from environment config.", admin_user.username)

    # 3. Sync discovered cameras from cameras.json, or seed default 8 DVR channels
    if db.query(Camera).count() == 0:
        registry = CameraRegistry()
        loaded_cams = registry.load()
        if loaded_cams:
            for cam_cfg in loaded_cams:
                cam = Camera(
                    id=cam_cfg.id,
                    name=cam_cfg.name,
                    location=cam_cfg.location,
                    channel=cam_cfg.channel,
                    enabled=cam_cfg.enabled,
                    ai_enabled=cam_cfg.ai_enabled,
                    motion_sensitivity=cam_cfg.motion_sensitivity,
                )
                db.add(cam)
                db.flush()
                db.add(
                    CameraStreamConfig(
                        camera_id=cam.id,
                        stream_profile=cam_cfg.stream_profile.value,
                        rtsp_channel_code=cam_cfg.rtsp_channel_code,
                        fps_limit=25,
                        rtsp_transport="tcp",
                        reconnect_delay_seconds=3.0,
                    )
                )
        else:
            for ch in range(1, 9):
                cam = Camera(
                    id=f"cam-{ch}",
                    name=f"Camera {ch}",
                    location=f"Channel {ch}",
                    channel=ch,
                    enabled=True,
                    ai_enabled=True,
                    motion_sensitivity=0.5,
                )
                db.add(cam)
                db.flush()
                db.add(
                    CameraStreamConfig(
                        camera_id=cam.id,
                        stream_profile="sub",
                        rtsp_channel_code=f"{ch}02",
                        fps_limit=25,
                        rtsp_transport="tcp",
                        reconnect_delay_seconds=3.0,
                    )
                )

    db.add(
        SystemLog(
            level="INFO",
            source="startup",
            message="Database initialized and verified.",
        )
    )
    db.commit()
