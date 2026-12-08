"""Event snapshot storage and retention cleanup service."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np

from app.core.config import DATA_DIR
from app.models.events import DetectionBox, MotionRegion

logger = logging.getLogger(__name__)

DEFAULT_SNAPSHOTS_DIR = DATA_DIR / "snapshots"


class SnapshotService:
    """Saves JPEG snapshots for triggered events and enforces retention policy."""

    def __init__(self, snapshots_dir: Path = DEFAULT_SNAPSHOTS_DIR) -> None:
        self._snapshots_dir = snapshots_dir
        self._snapshots_dir.mkdir(parents=True, exist_ok=True)

    @property
    def snapshots_dir(self) -> Path:
        return self._snapshots_dir

    @staticmethod
    def annotate_frame(
        frame: np.ndarray,
        detections: list[DetectionBox] | None = None,
        motion_regions: list[MotionRegion] | None = None,
    ) -> np.ndarray:
        """Draw detection bounding boxes and motion regions onto a copy of the frame."""
        annotated = frame.copy()

        if motion_regions:
            for region in motion_regions:
                b = region.bbox
                cv2.rectangle(annotated, (b.x1, b.y1), (b.x2, b.y2), (0, 180, 255), 1)

        if detections:
            for det in detections:
                b = det.bbox
                color = (0, 220, 120) if det.label == "person" else (255, 180, 50)
                cv2.rectangle(annotated, (b.x1, b.y1), (b.x2, b.y2), color, 2)
                text = f"{det.label} {det.confidence:.2f}"
                cv2.rectangle(
                    annotated,
                    (b.x1, max(0, b.y1 - 22)),
                    (min(annotated.shape[1], b.x1 + len(text) * 9 + 8), b.y1),
                    color,
                    -1,
                )
                cv2.putText(
                    annotated,
                    text,
                    (b.x1 + 4, max(14, b.y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (15, 15, 15),
                    1,
                    cv2.LINE_AA,
                )

        return annotated

    def save_snapshot(
        self,
        camera_id: str,
        event_type: str,
        frame: np.ndarray,
        detections: list[DetectionBox] | None = None,
        motion_regions: list[MotionRegion] | None = None,
        jpeg_quality: int = 85,
    ) -> Path:
        """Save an annotated event snapshot as JPEG and return its file path."""
        now = datetime.now(timezone.utc)
        date_dir = self._snapshots_dir / camera_id / now.strftime("%Y-%m-%d")
        date_dir.mkdir(parents=True, exist_ok=True)

        filename = f"{now.strftime('%H%M%S_%f')}_{event_type}.jpg"
        file_path = date_dir / filename

        output = (
            self.annotate_frame(frame, detections=detections, motion_regions=motion_regions)
            if (detections or motion_regions)
            else frame
        )
        cv2.imwrite(str(file_path), output, [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality])
        return file_path

    def cleanup_older_than(self, retention_days: int) -> int:
        """Delete snapshots older than retention_days. Returns count of deleted files."""
        if retention_days <= 0:
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        deleted = 0
        for jpg in self._snapshots_dir.rglob("*.jpg"):
            try:
                mtime = datetime.fromtimestamp(jpg.stat().st_mtime, tz=timezone.utc)
                if mtime < cutoff:
                    jpg.unlink()
                    deleted += 1
            except OSError as exc:
                logger.warning("Failed to remove expired snapshot %s: %s", jpg, exc)
        return deleted
