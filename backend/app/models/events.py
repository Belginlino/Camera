"""Pydantic models for AI object detection, motion detection, and surveillance events."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel, Field

# COCO class IDs mapped to the 8 supported surveillance classes
SUPPORTED_COCO_CLASSES: dict[int, str] = {
    0: "person",
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
    15: "cat",
    16: "dog",
}

ALLOWED_CLASS_NAMES: frozenset[str] = frozenset(SUPPORTED_COCO_CLASSES.values())


class EventSeverity(str, Enum):
    """Severity levels for surveillance events."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class BoundingBox(BaseModel):
    """Normalized or pixel bounding box coordinates."""

    x1: int
    y1: int
    x2: int
    y2: int


class DetectionBox(BaseModel):
    """Single detected object with class label, confidence, and bounding box."""

    label: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox: BoundingBox
    track_id: int | None = None


class DetectionResult(BaseModel):
    """Output of AI inference on a single sampled frame."""

    camera_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    detections: list[DetectionBox] = Field(default_factory=list)
    inference_ms: float = 0.0

    @property
    def has_person(self) -> bool:
        return any(d.label == "person" for d in self.detections)


class MotionRegion(BaseModel):
    """Detected motion bounding box and pixel area."""

    bbox: BoundingBox
    area: float


class MotionResult(BaseModel):
    """Output of OpenCV motion detection on a frame."""

    camera_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    motion_detected: bool = False
    motion_score: float = 0.0
    regions: list[MotionRegion] = Field(default_factory=list)
    should_trigger_event: bool = False
