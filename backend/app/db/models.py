"""Normalized 10-table SQLAlchemy ORM schema for the AI CCTV Surveillance System."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utcnow


class Role(Base, TimestampMixin):
    """1. RBAC roles (admin, operator, viewer)."""

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    permissions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)

    users: Mapped[list["User"]] = relationship("User", back_populates="role")


class User(Base, TimestampMixin):
    """2. Application users (never stores DVR passwords)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    role: Mapped["Role"] = relationship("Role", back_populates="users")
    settings: Mapped["UserSetting | None"] = relationship(
        "UserSetting", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    notifications: Mapped[list["Notification"]] = relationship(
        "Notification", back_populates="user"
    )


class Camera(Base, TimestampMixin):
    """3. Physical/logical DVR camera channels (1..8)."""

    __tablename__ = "cameras"
    __table_args__ = (
        CheckConstraint("channel >= 1 AND channel <= 8", name="ck_cameras_channel_range"),
        CheckConstraint(
            "motion_sensitivity >= 0.0 AND motion_sensitivity <= 1.0",
            name="ck_cameras_motion_sensitivity",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    location: Mapped[str] = mapped_column(String(120), default="Unassigned", nullable=False)
    channel: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    motion_sensitivity: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    ai_confidence_threshold: Mapped[float] = mapped_column(Float, default=0.45, nullable=False)
    alert_cooldown_seconds: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)

    stream_config: Mapped["CameraStreamConfig | None"] = relationship(
        "CameraStreamConfig",
        back_populates="camera",
        uselist=False,
        cascade="all, delete-orphan",
    )
    detection_events: Mapped[list["DetectionEvent"]] = relationship(
        "DetectionEvent", back_populates="camera", cascade="all, delete-orphan"
    )
    motion_events: Mapped[list["MotionEvent"]] = relationship(
        "MotionEvent", back_populates="camera", cascade="all, delete-orphan"
    )
    snapshots: Mapped[list["EventSnapshot"]] = relationship(
        "EventSnapshot", back_populates="camera", cascade="all, delete-orphan"
    )


class CameraStreamConfig(Base, TimestampMixin):
    """4. Per-camera RTSP stream parameters (no plaintext credentials)."""

    __tablename__ = "camera_stream_configs"
    __table_args__ = (
        CheckConstraint("stream_profile IN ('main', 'sub')", name="ck_stream_profile"),
        CheckConstraint("fps_limit >= 1 AND fps_limit <= 30", name="ck_fps_limit"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[str] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    stream_profile: Mapped[str] = mapped_column(String(16), default="sub", nullable=False)
    rtsp_channel_code: Mapped[str] = mapped_column(String(16), nullable=False)
    fps_limit: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    rtsp_transport: Mapped[str] = mapped_column(String(8), default="tcp", nullable=False)
    reconnect_delay_seconds: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)

    camera: Mapped["Camera"] = relationship("Camera", back_populates="stream_config")


class DetectionEvent(Base, TimestampMixin):
    """5. YOLO AI object detection events."""

    __tablename__ = "detection_events"
    __table_args__ = (
        Index("ix_detection_events_cam_time", "camera_id", "detected_at"),
        Index("ix_detection_events_label_time", "label", "detected_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[str] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_json: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    inference_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    camera: Mapped["Camera"] = relationship("Camera", back_populates="detection_events")
    snapshots: Mapped[list["EventSnapshot"]] = relationship(
        "EventSnapshot", back_populates="detection_event", cascade="all, delete-orphan"
    )


class MotionEvent(Base, TimestampMixin):
    """6. OpenCV motion detection events."""

    __tablename__ = "motion_events"
    __table_args__ = (Index("ix_motion_events_cam_time", "camera_id", "detected_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[str] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    motion_score: Mapped[float] = mapped_column(Float, nullable=False)
    region_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    regions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="low", nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    camera: Mapped["Camera"] = relationship("Camera", back_populates="motion_events")
    snapshots: Mapped[list["EventSnapshot"]] = relationship(
        "EventSnapshot", back_populates="motion_event", cascade="all, delete-orphan"
    )


class EventSnapshot(Base, TimestampMixin):
    """7. JPEG snapshots linked to detection or motion events."""

    __tablename__ = "event_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[str] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    detection_event_id: Mapped[int | None] = mapped_column(
        ForeignKey("detection_events.id", ondelete="CASCADE"), nullable=True, index=True
    )
    motion_event_id: Mapped[int | None] = mapped_column(
        ForeignKey("motion_events.id", ondelete="CASCADE"), nullable=True, index=True
    )
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    camera: Mapped["Camera"] = relationship("Camera", back_populates="snapshots")
    detection_event: Mapped["DetectionEvent | None"] = relationship(
        "DetectionEvent", back_populates="snapshots"
    )
    motion_event: Mapped["MotionEvent | None"] = relationship(
        "MotionEvent", back_populates="snapshots"
    )


class Notification(Base, TimestampMixin):
    """8. System & surveillance notifications."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_read_created", "is_read", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    camera_id: Mapped[str | None] = mapped_column(
        ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="info", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User | None"] = relationship("User", back_populates="notifications")


class SystemLog(Base, TimestampMixin):
    """9. Structured audit & system event logs."""

    __tablename__ = "system_logs"
    __table_args__ = (Index("ix_system_logs_level_created", "level", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class UserSetting(Base, TimestampMixin):
    """10. Per-user surveillance preferences & retention settings."""

    __tablename__ = "user_settings"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_settings_user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    browser_notifications_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    retention_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    default_grid_layout: Mapped[str] = mapped_column(String(16), default="2x2", nullable=False)
    ai_confidence_threshold: Mapped[float] = mapped_column(Float, default=0.35, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="settings")


class CameraZone(Base, TimestampMixin):
    """11. Configurable polygon intrusion zones & virtual crossing lines per camera."""

    __tablename__ = "camera_zones"
    __table_args__ = (
        CheckConstraint("zone_type IN ('intrusion', 'line')", name="ck_zone_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[str] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(16), nullable=False)
    points_json: Mapped[str] = mapped_column(Text, nullable=False)
    loitering_seconds: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    entry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    exit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class RecordingSegment(Base, TimestampMixin):
    """12. Optional local MP4 recording segments (continuous, motion, or event)."""

    __tablename__ = "recording_segments"
    __table_args__ = (
        Index("ix_recording_segments_cam_time", "camera_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[str] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recording_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
