"""Optional MP4 clip recording, Hikvision playback URL helper, and storage monitoring."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np

from app.core.config import DATA_DIR, DVRConfig

logger = logging.getLogger(__name__)

DEFAULT_RECORDINGS_DIR = DATA_DIR / "recordings"


class RecordingService:
    """Manages optional local MP4 clips, disk usage metrics, and retention cleanup."""

    def __init__(self, recordings_dir: Path = DEFAULT_RECORDINGS_DIR) -> None:
        self._recordings_dir = recordings_dir
        self._recordings_dir.mkdir(parents=True, exist_ok=True)

    @property
    def recordings_dir(self) -> Path:
        return self._recordings_dir

    def save_clip(
        self,
        camera_id: str,
        recording_type: str,
        frames: list[np.ndarray],
        fps: float = 10.0,
    ) -> tuple[Path, float, int]:
        """Write a sequence of BGR frames to an MP4 clip. Returns (path, duration_s, size_bytes)."""
        if not frames:
            raise ValueError("Cannot save an empty frame sequence.")

        now = datetime.now(timezone.utc)
        day_dir = self._recordings_dir / camera_id / now.strftime("%Y-%m-%d")
        day_dir.mkdir(parents=True, exist_ok=True)
        out_path = day_dir / f"{now.strftime('%H%M%S_%f')}_{recording_type}.mp4"

        h, w = frames[0].shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(out_path), fourcc, max(1.0, fps), (w, h))
        try:
            for frame in frames:
                if frame.shape[:2] != (h, w):
                    frame = cv2.resize(frame, (w, h))
                writer.write(frame)
        finally:
            writer.release()

        duration_s = round(len(frames) / max(1.0, fps), 2)
        size_bytes = out_path.stat().st_size if out_path.exists() else 0
        return out_path, duration_s, size_bytes

    def get_storage_usage(self, snapshots_dir: Path | None = None) -> dict[str, float | int]:
        """Return local recording/snapshot storage usage and disk capacity."""
        rec_bytes = sum(p.stat().st_size for p in self._recordings_dir.rglob("*.mp4") if p.is_file())
        rec_count = sum(1 for p in self._recordings_dir.rglob("*.mp4") if p.is_file())

        snap_dir = snapshots_dir or (PROJECT_ROOT / "data" / "snapshots")
        snap_bytes = (
            sum(p.stat().st_size for p in snap_dir.rglob("*.jpg") if p.is_file())
            if snap_dir.exists()
            else 0
        )

        usage = shutil.disk_usage(self._recordings_dir)
        return {
            "recordings_count": rec_count,
            "recordings_mb": round(rec_bytes / (1024 * 1024), 2),
            "snapshots_mb": round(snap_bytes / (1024 * 1024), 2),
            "disk_free_gb": round(usage.free / (1024**3), 2),
            "disk_total_gb": round(usage.total / (1024**3), 2),
        }

    def cleanup_older_than(self, retention_days: int) -> int:
        """Delete MP4 recordings older than retention_days."""
        if retention_days <= 0:
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        deleted = 0
        for mp4 in self._recordings_dir.rglob("*.mp4"):
            try:
                mtime = datetime.fromtimestamp(mp4.stat().st_mtime, tz=timezone.utc)
                if mtime < cutoff:
                    mp4.unlink()
                    deleted += 1
            except OSError as exc:
                logger.warning("Failed to remove expired recording %s: %s", mp4, exc)
        return deleted

    @staticmethod
    def build_hikvision_playback_url(
        dvr_config: DVRConfig,
        channel: int,
        start_utc: datetime,
        end_utc: datetime,
    ) -> str:
        """Build an authorized Hikvision DVR RTSP playback URL for existing DVR HDD recordings."""
        base = dvr_config.build_rtsp_url(f"{channel}01").replace(
            "/Streaming/Channels/", "/Streaming/tracks/"
        )
        s = start_utc.strftime("%Y%m%dT%H%M%SZ")
        e = end_utc.strftime("%Y%m%dT%H%M%SZ")
        return f"{base}?starttime={s}&endtime={e}"
