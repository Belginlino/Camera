"""Camera configuration registry and DVR channel discovery."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Iterable

import cv2

from app.core.config import DATA_DIR, DVRConfig
from app.models.camera import CameraConfig, StreamProfile

logger = logging.getLogger(__name__)

DEFAULT_CAMERAS_PATH = DATA_DIR / "config" / "cameras.json"


def probe_dvr_channel(
    dvr_config: DVRConfig,
    channel: int,
    stream_profile: StreamProfile = StreamProfile.SUB,
    timeout_ms: int = 3500,
) -> tuple[bool, int, int, str | None]:
    """Probe a single Hikvision DVR channel (1..8) to check if a camera is connected.

    Returns:
        (is_available, width, height, error_message)
    """
    suffix = "01" if stream_profile == StreamProfile.MAIN else "02"
    code = f"{channel}{suffix}"
    rtsp_url = dvr_config.build_rtsp_url(code)

    timeout_us = max(timeout_ms, 1000) * 1000
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
        f"rtsp_transport;{dvr_config.rtsp_transport}|stimeout;{timeout_us}"
    )

    open_prop = getattr(
        cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC", getattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MS", None)
    )
    read_prop = getattr(
        cv2, "CAP_PROP_READ_TIMEOUT_MSEC", getattr(cv2, "CAP_PROP_READ_TIMEOUT_MS", None)
    )
    params: list[int] = []
    if open_prop is not None:
        params.extend([open_prop, timeout_ms])
    if read_prop is not None:
        params.extend([read_prop, timeout_ms])

    cap = (
        cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG, params)
        if params
        else cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
    )
    try:
        if not cap.isOpened():
            return False, 0, 0, "Stream failed to open"
        ret, frame = cap.read()
        if not ret or frame is None:
            return False, 0, 0, "Opened stream but failed to read frame"
        h, w = frame.shape[:2]
        return True, w, h, None
    except Exception as exc:  # pragma: no cover - defensive around native OpenCV
        return False, 0, 0, str(exc)
    finally:
        cap.release()


class CameraRegistry:
    """Manages persistent camera configurations (without storing credentials)."""

    def __init__(self, config_path: Path = DEFAULT_CAMERAS_PATH) -> None:
        self._config_path = config_path
        self._cameras: dict[str, CameraConfig] = {}

    @property
    def config_path(self) -> Path:
        return self._config_path

    def load(self) -> list[CameraConfig]:
        """Load camera configs from disk, or return empty list if none exist yet."""
        if not self._config_path.exists():
            self._cameras = {}
            return []

        raw = json.loads(self._config_path.read_text(encoding="utf-8"))
        loaded: dict[str, CameraConfig] = {}
        for item in raw:
            cam = CameraConfig.model_validate(item)
            loaded[cam.id] = cam
        self._cameras = loaded
        return list(self._cameras.values())

    def save(self) -> None:
        """Persist camera configs to disk."""
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [cam.model_dump(mode="json") for cam in self.list_all()]
        self._config_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def list_all(self) -> list[CameraConfig]:
        """Return all configured cameras ordered by DVR channel."""
        return sorted(self._cameras.values(), key=lambda c: c.channel)

    def get(self, camera_id: str) -> CameraConfig | None:
        return self._cameras.get(camera_id)

    def upsert(self, camera: CameraConfig, persist: bool = True) -> CameraConfig:
        """Add or update a camera configuration, preventing duplicate channel assignment."""
        for existing_id, existing in self._cameras.items():
            if existing.channel == camera.channel and existing_id != camera.id:
                raise ValueError(
                    f"Channel {camera.channel} is already assigned to '{existing_id}'."
                )
        self._cameras[camera.id] = camera
        if persist:
            self.save()
        return camera

    def remove(self, camera_id: str, persist: bool = True) -> bool:
        removed = self._cameras.pop(camera_id, None)
        if removed is not None and persist:
            self.save()
        return removed is not None

    def discover_channels(
        self,
        dvr_config: DVRConfig,
        channels: Iterable[int] = range(1, 9),
        timeout_ms: int = 3500,
        persist: bool = True,
    ) -> list[CameraConfig]:
        """Probe DVR channels 1..8 and register active channels as sub-stream cameras."""
        discovered: list[CameraConfig] = []
        for ch in channels:
            ok, w, h, err = probe_dvr_channel(
                dvr_config=dvr_config,
                channel=ch,
                stream_profile=StreamProfile.SUB,
                timeout_ms=timeout_ms,
            )
            cam_id = f"cam-{ch}"
            if ok:
                logger.info("Channel %d active (%dx%d)", ch, w, h)
                existing = self._cameras.get(cam_id)
                cam = CameraConfig(
                    id=cam_id,
                    name=existing.name if existing else f"Camera {ch}",
                    location=existing.location if existing else f"Channel {ch}",
                    channel=ch,
                    stream_profile=existing.stream_profile if existing else StreamProfile.SUB,
                    enabled=True,
                    fps_limit=existing.fps_limit if existing else 15,
                    motion_sensitivity=existing.motion_sensitivity if existing else 0.5,
                    ai_enabled=existing.ai_enabled if existing else True,
                )
                self.upsert(cam, persist=False)
                discovered.append(cam)
            else:
                logger.info("Channel %d unavailable (%s)", ch, err)

        if persist:
            self.save()
        return discovered
