"""Advanced AI analytics: polygon intrusion, virtual line crossing, entry/exit, loitering."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

import cv2
import numpy as np

from app.models.events import DetectionBox


@dataclass
class ZoneRule:
    """Configurable polygon intrusion zone or virtual crossing line (normalized 0..1 coords)."""

    id: int
    camera_id: str
    name: str
    zone_type: str  # "intrusion" | "line"
    points: list[tuple[float, float]]
    loitering_seconds: float = 15.0
    enabled: bool = True


@dataclass
class AnalyticsAlert:
    """Structured alert emitted by ZoneAnalyticsService."""

    camera_id: str
    zone_id: int
    zone_name: str
    alert_type: str  # "intrusion" | "line_entry" | "line_exit" | "loitering"
    label: str
    track_id: int | None
    confidence: float


@dataclass
class _TrackHistory:
    last_point: tuple[float, float]
    zone_enter_times: dict[int, float] = field(default_factory=dict)


def _segments_intersect(
    p1: tuple[float, float],
    p2: tuple[float, float],
    q1: tuple[float, float],
    q2: tuple[float, float],
) -> bool:
    """Return True if line segment p1-p2 intersects segment q1-q2."""

    def ccw(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
        return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])

    return (ccw(p1, q1, q2) * ccw(p2, q1, q2) < 0) and (
        ccw(p1, p2, q1) * ccw(p1, p2, q2) < 0
    )


def _cross_direction(
    line_a: tuple[float, float],
    line_b: tuple[float, float],
    prev_pt: tuple[float, float],
    curr_pt: tuple[float, float],
) -> str:
    """Determine 'entry' vs 'exit' based on signed cross product relative to line_a -> line_b."""
    dx = line_b[0] - line_a[0]
    dy = line_b[1] - line_a[1]
    side_curr = dx * (curr_pt[1] - line_a[1]) - dy * (curr_pt[0] - line_a[0])
    return "entry" if side_curr >= 0 else "exit"


class ZoneAnalyticsService:
    """Stateful per-camera zone, line-crossing, loitering, and duplicate-suppression engine."""

    def __init__(self, default_cooldown_seconds: float = 10.0) -> None:
        self._default_cooldown = default_cooldown_seconds
        self._lock = threading.Lock()
        self._zones_by_cam: dict[str, list[ZoneRule]] = {}
        self._tracks: dict[tuple[str, int], _TrackHistory] = {}
        self._last_alert_at: dict[tuple[str, int, str, int | None], float] = {}

    def set_camera_zones(self, camera_id: str, zones: list[ZoneRule]) -> None:
        with self._lock:
            self._zones_by_cam[camera_id] = [z for z in zones if z.enabled]

    def _is_suppressed(
        self,
        camera_id: str,
        zone_id: int,
        alert_type: str,
        track_id: int | None,
        cooldown_seconds: float,
        now: float,
    ) -> bool:
        key = (camera_id, zone_id, alert_type, track_id)
        prev = self._last_alert_at.get(key)
        if prev is not None and (now - prev) < cooldown_seconds:
            return True
        self._last_alert_at[key] = now
        return False

    def evaluate(
        self,
        camera_id: str,
        detections: list[DetectionBox],
        frame_width: int,
        frame_height: int,
        cooldown_seconds: float | None = None,
        now: float | None = None,
    ) -> list[AnalyticsAlert]:
        """Evaluate detections against configured zones/lines for a camera."""
        if frame_width <= 0 or frame_height <= 0:
            return []

        ts = now if now is not None else time.monotonic()
        cooldown = cooldown_seconds if cooldown_seconds is not None else self._default_cooldown
        alerts: list[AnalyticsAlert] = []

        with self._lock:
            zones = list(self._zones_by_cam.get(camera_id, []))
            if not zones:
                return []

            for det in detections:
                # Use bottom-center of bounding box normalized to [0..1]
                cx = ((det.bbox.x1 + det.bbox.x2) / 2.0) / float(frame_width)
                cy = float(det.bbox.y2) / float(frame_height)
                pt = (max(0.0, min(1.0, cx)), max(0.0, min(1.0, cy)))

                track_key = (camera_id, det.track_id) if det.track_id is not None else None
                history = self._tracks.get(track_key) if track_key is not None else None
                prev_pt = history.last_point if history is not None else None

                for zone in zones:
                    if zone.zone_type == "intrusion" and len(zone.points) >= 3:
                        poly = np.array(zone.points, dtype=np.float32)
                        inside = cv2.pointPolygonTest(poly, pt, False) >= 0
                        if inside:
                            if not self._is_suppressed(
                                camera_id, zone.id, "intrusion", det.track_id, cooldown, ts
                            ):
                                alerts.append(
                                    AnalyticsAlert(
                                        camera_id=camera_id,
                                        zone_id=zone.id,
                                        zone_name=zone.name,
                                        alert_type="intrusion",
                                        label=det.label,
                                        track_id=det.track_id,
                                        confidence=det.confidence,
                                    )
                                )
                            if history is not None:
                                enter_ts = history.zone_enter_times.setdefault(zone.id, ts)
                                if (ts - enter_ts) >= zone.loitering_seconds:
                                    if not self._is_suppressed(
                                        camera_id, zone.id, "loitering", det.track_id, cooldown, ts
                                    ):
                                        alerts.append(
                                            AnalyticsAlert(
                                                camera_id=camera_id,
                                                zone_id=zone.id,
                                                zone_name=zone.name,
                                                alert_type="loitering",
                                                label=det.label,
                                                track_id=det.track_id,
                                                confidence=det.confidence,
                                            )
                                        )
                        elif history is not None:
                            history.zone_enter_times.pop(zone.id, None)

                    elif zone.zone_type == "line" and len(zone.points) >= 2 and prev_pt is not None:
                        la, lb = zone.points[0], zone.points[1]
                        if _segments_intersect(prev_pt, pt, la, lb):
                            direction = _cross_direction(la, lb, prev_pt, pt)
                            alert_type = f"line_{direction}"
                            if not self._is_suppressed(
                                camera_id, zone.id, alert_type, det.track_id, cooldown, ts
                            ):
                                alerts.append(
                                    AnalyticsAlert(
                                        camera_id=camera_id,
                                        zone_id=zone.id,
                                        zone_name=zone.name,
                                        alert_type=alert_type,
                                        label=det.label,
                                        track_id=det.track_id,
                                        confidence=det.confidence,
                                    )
                                )

                if track_key is not None:
                    if history is None:
                        self._tracks[track_key] = _TrackHistory(last_point=pt)
                    else:
                        history.last_point = pt

        return alerts
