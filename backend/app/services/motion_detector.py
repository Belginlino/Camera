"""OpenCV-based per-camera motion detection with false-positive filtering and debounce."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

from app.models.events import BoundingBox, MotionRegion, MotionResult


@dataclass
class _CameraMotionState:
    subtractor: cv2.BackgroundSubtractorMOG2
    warmup_frames: int = 0
    consecutive_motion_frames: int = 0
    last_event_time: float = 0.0


class MotionDetectorService:
    """Detects significant motion per camera while filtering lighting flicker and noise."""

    def __init__(
        self,
        analysis_width: int = 320,
        warmup_frame_count: int = 25,
        min_consecutive_frames: int = 2,
        event_cooldown_seconds: float = 8.0,
    ) -> None:
        self._analysis_width = analysis_width
        self._warmup_frame_count = warmup_frame_count
        self._min_consecutive_frames = min_consecutive_frames
        self._event_cooldown_seconds = event_cooldown_seconds
        self._states: dict[str, _CameraMotionState] = {}
        self._lock = threading.Lock()

    def _get_or_create_state(self, camera_id: str) -> _CameraMotionState:
        state = self._states.get(camera_id)
        if state is None:
            subtractor = cv2.createBackgroundSubtractorMOG2(
                history=300,
                varThreshold=36,
                detectShadows=False,
            )
            state = _CameraMotionState(subtractor=subtractor)
            self._states[camera_id] = state
        return state

    def reset_camera(self, camera_id: str) -> None:
        """Reset background model for a camera (e.g., after reconnect)."""
        with self._lock:
            self._states.pop(camera_id, None)

    def analyze_frame(
        self,
        camera_id: str,
        frame: np.ndarray,
        sensitivity: float = 0.5,
    ) -> MotionResult:
        """Analyze a BGR frame for motion, scaling bounding boxes back to original size.

        Args:
            camera_id: Unique camera identifier.
            frame: BGR numpy frame from OpenCV.
            sensitivity: 0.0 (least sensitive) to 1.0 (most sensitive).
        """
        orig_h, orig_w = frame.shape[:2]
        scale = self._analysis_width / float(max(1, orig_w))
        resized_w = self._analysis_width
        resized_h = max(1, int(orig_h * scale))

        small = cv2.resize(frame, (resized_w, resized_h), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (9, 9), 0)

        # Sensitivity maps to minimum contour area ratio (higher sensitivity -> smaller min area)
        clamped_sens = max(0.0, min(1.0, sensitivity))
        frame_area = float(resized_w * resized_h)
        min_area_ratio = 0.025 - (clamped_sens * 0.021)  # 2.5% down to 0.4% of frame
        min_contour_area = max(60.0, frame_area * min_area_ratio)

        with self._lock:
            state = self._get_or_create_state(camera_id)
            fg_mask = state.subtractor.apply(blurred)
            state.warmup_frames += 1

            # Ignore initial frames while MOG2 learns the static background
            if state.warmup_frames < self._warmup_frame_count:
                return MotionResult(camera_id=camera_id, motion_detected=False)

            # Morphological open + dilate to remove camera grain / leaf jitter
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            cleaned = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel, iterations=1)
            cleaned = cv2.dilate(cleaned, kernel, iterations=2)

            contours, _ = cv2.findContours(
                cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )

            regions: list[MotionRegion] = []
            total_motion_area = 0.0
            inv_scale_x = orig_w / float(resized_w)
            inv_scale_y = orig_h / float(resized_h)

            for cnt in contours:
                area = cv2.contourArea(cnt)
                if area < min_contour_area:
                    continue
                x, y, w, h = cv2.boundingRect(cnt)
                regions.append(
                    MotionRegion(
                        bbox=BoundingBox(
                            x1=int(x * inv_scale_x),
                            y1=int(y * inv_scale_y),
                            x2=int((x + w) * inv_scale_x),
                            y2=int((y + h) * inv_scale_y),
                        ),
                        area=round(area * inv_scale_x * inv_scale_y, 1),
                    )
                )
                total_motion_area += area

            motion_detected = len(regions) > 0
            if motion_detected:
                state.consecutive_motion_frames += 1
            else:
                state.consecutive_motion_frames = 0

            now = time.monotonic()
            should_trigger = (
                motion_detected
                and state.consecutive_motion_frames >= self._min_consecutive_frames
                and (now - state.last_event_time) >= self._event_cooldown_seconds
            )
            if should_trigger:
                state.last_event_time = now

        motion_score = min(1.0, total_motion_area / max(1.0, frame_area * 0.25))
        return MotionResult(
            camera_id=camera_id,
            motion_detected=motion_detected,
            motion_score=round(motion_score, 3),
            regions=regions,
            should_trigger_event=should_trigger,
        )
