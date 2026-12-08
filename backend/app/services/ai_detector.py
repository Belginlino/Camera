"""Ultralytics YOLO AI object detection service for surveillance frames."""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

import numpy as np
from ultralytics import YOLO

from app.core.config import DATA_DIR
from app.models.events import (
    BoundingBox,
    DetectionBox,
    DetectionResult,
    SUPPORTED_COCO_CLASSES,
)

logger = logging.getLogger(__name__)

DEFAULT_MODEL_PATH = Path(
    os.getenv("AI_MODEL_PATH", str(DATA_DIR / "models" / os.getenv("AI_MODEL_NAME", "yolo11s.pt")))
)


class AIDetectorService:
    """Thread-safe YOLO object detector restricted to supported surveillance classes."""

    def __init__(
        self,
        model_name_or_path: str | Path = DEFAULT_MODEL_PATH,
        confidence_threshold: float = 0.45,
        imgsz: int = 640,
        device: str | None = None,
    ) -> None:
        self._model_path = Path(model_name_or_path)
        self._confidence_threshold = confidence_threshold
        self._imgsz = imgsz
        self._device = device
        self._lock = threading.Lock()
        self._model: YOLO | None = None

    def load_model(self) -> None:
        """Load the YOLO model weights (downloads automatically on first use if needed)."""
        with self._lock:
            if self._model is not None:
                return
            self._model_path.parent.mkdir(parents=True, exist_ok=True)
            logger.info("Loading YOLO model: %s", self._model_path)
            self._model = YOLO(str(self._model_path))
            logger.info("YOLO model loaded successfully.")

    def detect(
        self,
        camera_id: str,
        frame: np.ndarray,
        confidence_threshold: float | None = None,
        use_tracking: bool = True,
    ) -> DetectionResult:
        """Run object detection (with optional ByteTrack IDs) on a single BGR frame."""
        if self._model is None:
            self.load_model()

        conf = (
            confidence_threshold
            if confidence_threshold is not None
            else self._confidence_threshold
        )
        target_class_ids = list(SUPPORTED_COCO_CLASSES.keys())

        t0 = time.perf_counter()
        with self._lock:
            assert self._model is not None
            if use_tracking:
                results = self._model.track(
                    source=frame,
                    conf=conf,
                    imgsz=self._imgsz,
                    classes=target_class_ids,
                    device=self._device,
                    persist=True,
                    tracker="bytetrack.yaml",
                    verbose=False,
                )
            else:
                results = self._model.predict(
                    source=frame,
                    conf=conf,
                    imgsz=self._imgsz,
                    classes=target_class_ids,
                    device=self._device,
                    verbose=False,
                )
        inference_ms = (time.perf_counter() - t0) * 1000.0

        detections: list[DetectionBox] = []
        if results:
            boxes = results[0].boxes
            if boxes is not None:
                for box in boxes:
                    cls_id = int(box.cls[0].item())
                    label = SUPPORTED_COCO_CLASSES.get(cls_id)
                    if label is None:
                        continue
                    score = float(box.conf[0].item())
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    track_id = int(box.id[0].item()) if box.id is not None else None
                    detections.append(
                        DetectionBox(
                            label=label,
                            confidence=round(score, 3),
                            bbox=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2),
                            track_id=track_id,
                        )
                    )

        return DetectionResult(
            camera_id=camera_id,
            detections=detections,
            inference_ms=round(inference_ms, 1),
        )
