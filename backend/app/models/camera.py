"""Pydantic models for multi-camera configuration and runtime stream state."""

from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, Field


class StreamProfile(str, Enum):
    """Hikvision stream profile: main (01) or sub-stream (02)."""

    MAIN = "main"
    SUB = "sub"


class ConnectionStatus(str, Enum):
    """Lifecycle states for a camera RTSP worker."""

    DISABLED = "disabled"
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    ERROR = "error"


class CameraConfig(BaseModel):
    """Configuration for a single Hikvision DVR camera channel (no credentials stored here)."""

    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=100)
    location: str = Field(default="Unassigned", max_length=120)
    channel: int = Field(..., ge=1, le=8)
    stream_profile: StreamProfile = StreamProfile.SUB
    enabled: bool = True
    fps_limit: int = Field(default=15, ge=1, le=30)
    motion_sensitivity: float = Field(default=0.5, ge=0.0, le=1.0)
    ai_enabled: bool = True

    @property
    def rtsp_channel_code(self) -> str:
        """Return Hikvision RTSP channel identifier (e.g. 101/102 .. 801/802)."""
        suffix = "01" if self.stream_profile == StreamProfile.MAIN else "02"
        return f"{self.channel}{suffix}"


class CameraRuntimeState(BaseModel):
    """Live telemetry snapshot for a camera stream."""

    camera_id: str
    name: str
    location: str
    channel: int
    rtsp_channel_code: str
    enabled: bool
    status: ConnectionStatus
    fps: float = 0.0
    width: int = 0
    height: int = 0
    frames_received: int = 0
    reconnect_count: int = 0
    last_error: str | None = None
    last_frame_at: float | None = None
