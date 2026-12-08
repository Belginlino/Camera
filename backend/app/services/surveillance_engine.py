"""Background surveillance engine coordinating RTSP streams, AI, motion, DB, and WS events."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.core.config import DVRConfig
from app.db.models import (
    Camera,
    CameraStreamConfig,
    CameraZone,
    DetectionEvent,
    EventSnapshot,
    MotionEvent,
    Notification,
    SystemLog,
)
from app.db.session import SessionLocal
from app.models.camera import CameraConfig, ConnectionStatus, StreamProfile
from app.models.events import EventSeverity
from app.services.ai_detector import AIDetectorService
from app.services.motion_detector import MotionDetectorService
from app.services.rtsp_manager import RTSPStreamManager
from app.services.snapshot_service import SnapshotService
from app.services.zone_analytics import ZoneAnalyticsService, ZoneRule

logger = logging.getLogger(__name__)


class EventBroadcaster:
    """Thread-safe async pub/sub hub pushing surveillance events to WebSocket clients."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._lock = threading.Lock()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        with self._lock:
            self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(q)

    def publish_from_thread(self, payload: dict[str, Any]) -> None:
        if self._loop is None or self._loop.is_closed():
            return
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            self._loop.call_soon_threadsafe(self._try_put, q, payload)

    @staticmethod
    def _try_put(q: asyncio.Queue[dict[str, Any]], payload: dict[str, Any]) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass


class SurveillanceEngine:
    """Orchestrates RTSP streams, sampled YOLO inference, motion detection, and persistence."""

    def __init__(self, dvr_config: DVRConfig | None = None) -> None:
        self.dvr_config = dvr_config or DVRConfig.from_env()
        self.stream_manager = RTSPStreamManager(dvr_config=self.dvr_config, queue_size=2)
        self.motion_detector = MotionDetectorService()
        self.ai_detector = AIDetectorService(confidence_threshold=0.45, imgsz=480)
        self.snapshots = SnapshotService()
        self.zone_analytics = ZoneAnalyticsService()
        self.broadcaster = EventBroadcaster()

        self._stop_event = threading.Event()
        self._worker_thread: threading.Thread | None = None
        self._camera_configs: dict[str, CameraConfig] = {}
        self._config_lock = threading.Lock()
        self._overlay_lock = threading.Lock()
        self._latest_detections: dict[str, tuple[float, list]] = {}
        self._latest_motion: dict[str, tuple[float, list]] = {}
        self._last_status: dict[str, ConnectionStatus] = {}
        self._last_det_event_at: dict[str, float] = {}
        self._last_ai_per_cam: dict[str, float] = {}

    def get_latest_overlay(self, camera_id: str) -> tuple[list | None, list | None]:
        """Return recent detection boxes (<2.5s) and motion regions (<1.5s) for live rendering."""
        now = time.monotonic()
        with self._overlay_lock:
            det_entry = self._latest_detections.get(camera_id)
            mot_entry = self._latest_motion.get(camera_id)
        dets = det_entry[1] if (det_entry and (now - det_entry[0]) <= 2.5) else None
        mots = mot_entry[1] if (mot_entry and (now - mot_entry[0]) <= 1.5) else None
        return dets, mots

    def reload_cameras_from_db(self, db: Session) -> list[CameraConfig]:
        """Load camera configs from PostgreSQL/SQLite and reconcile active RTSP workers."""
        rows = db.query(Camera).options(joinedload(Camera.stream_config)).order_by(Camera.channel).all()
        configs: list[CameraConfig] = []
        for row in rows:
            profile_str = row.stream_config.stream_profile if row.stream_config else "sub"
            fps_limit = row.stream_config.fps_limit if row.stream_config else 10
            configs.append(
                CameraConfig(
                    id=row.id,
                    name=row.name,
                    location=row.location,
                    channel=row.channel,
                    stream_profile=StreamProfile(profile_str),
                    enabled=row.enabled,
                    fps_limit=fps_limit,
                    motion_sensitivity=row.motion_sensitivity,
                    ai_enabled=row.ai_enabled,
                )
            )

        with self._config_lock:
            new_map = {c.id: c for c in configs}
            old_ids = set(self._camera_configs.keys())
            new_ids = set(new_map.keys())
            self._camera_configs = new_map

        # Stop removed or disabled cameras
        for cid in old_ids - new_ids:
            self.stream_manager.stop_camera(cid)
        for cid, cfg in new_map.items():
            if not cfg.enabled:
                self.stream_manager.stop_camera(cid)

        # Start newly enabled cameras (only if credentials exist)
        if self.dvr_config.username and self.dvr_config.password:
            for cfg in configs:
                if cfg.enabled:
                    self.stream_manager.start_camera(cfg)

        return configs

    def reload_zones_from_db(self, db: Session) -> None:
        """Load configurable intrusion zones & crossing lines from DB."""
        rows = db.query(CameraZone).filter(CameraZone.enabled.is_(True)).all()
        by_cam: dict[str, list[ZoneRule]] = {}
        for z in rows:
            pts = [(float(p[0]), float(p[1])) for p in json.loads(z.points_json)]
            by_cam.setdefault(z.camera_id, []).append(
                ZoneRule(
                    id=z.id,
                    camera_id=z.camera_id,
                    name=z.name,
                    zone_type=z.zone_type,
                    points=pts,
                    loitering_seconds=z.loitering_seconds,
                    enabled=z.enabled,
                )
            )
        for cam_id in list(self._camera_configs.keys()):
            self.zone_analytics.set_camera_zones(cam_id, by_cam.get(cam_id, []))

    def start(self) -> None:
        """Start RTSP streams and the background AI + motion analysis loop."""
        with SessionLocal() as db:
            self.reload_cameras_from_db(db)
            self.reload_zones_from_db(db)

        if self._worker_thread is not None and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        self._worker_thread = threading.Thread(
            target=self._analysis_loop,
            name="surveillance-ai-loop",
            daemon=True,
        )
        self._worker_thread.start()
        logger.info("SurveillanceEngine started.")

    def stop(self) -> None:
        """Stop analysis thread and all RTSP stream workers cleanly."""
        self._stop_event.set()
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=4.0)
        self.stream_manager.stop_all()
        logger.info("SurveillanceEngine stopped.")

    def _record_status_transitions(self) -> None:
        for st in self.stream_manager.get_all_states():
            prev = self._last_status.get(st.camera_id)
            if prev == st.status:
                continue
            self._last_status[st.camera_id] = st.status

            if prev is None:
                continue
            if st.status in (ConnectionStatus.ERROR, ConnectionStatus.RECONNECTING):
                self._persist_notification(
                    camera_id=st.camera_id,
                    event_type="camera_disconnected",
                    title=f"{st.name} disconnected",
                    message=st.last_error or "RTSP stream interrupted; attempting reconnect.",
                    severity="warning",
                )
            elif st.status == ConnectionStatus.CONNECTED and prev in (
                ConnectionStatus.RECONNECTING,
                ConnectionStatus.ERROR,
            ):
                self._persist_notification(
                    camera_id=st.camera_id,
                    event_type="camera_reconnected",
                    title=f"{st.name} reconnected",
                    message=f"Channel {st.rtsp_channel_code} restored ({st.width}x{st.height}).",
                    severity="info",
                )

    def _persist_notification(
        self,
        camera_id: str | None,
        event_type: str,
        title: str,
        message: str,
        severity: str,
    ) -> None:
        try:
            with SessionLocal() as db:
                notif = Notification(
                    camera_id=camera_id,
                    event_type=event_type,
                    title=title,
                    message=message,
                    severity=severity,
                )
                db.add(notif)
                db.commit()
                db.refresh(notif)
                self.broadcaster.publish_from_thread(
                    {
                        "type": "notification",
                        "data": {
                            "id": notif.id,
                            "camera_id": notif.camera_id,
                            "event_type": notif.event_type,
                            "title": notif.title,
                            "message": notif.message,
                            "severity": notif.severity,
                            "created_at": notif.created_at.isoformat(),
                        },
                    }
                )
        except Exception as exc:
            logger.error("Failed to persist notification: %s", exc)

    def _analysis_loop(self) -> None:
        """Runs OpenCV motion checks and motion-prioritized sampled YOLO inference."""
        try:
            self.ai_detector.load_model()
        except Exception as exc:
            logger.error("Failed to pre-load YOLO model: %s", exc)

        rr_index = 0
        last_ai_run = 0.0
        ai_interval = 1.0

        while not self._stop_event.is_set():
            try:
                self._record_status_transitions()

                with self._config_lock:
                    active_cams = [c for c in self._camera_configs.values() if c.enabled]

                if not active_cams:
                    self._stop_event.wait(0.5)
                    continue

                motion_active_cams: list[CameraConfig] = []

                # 1. Motion detection pass on latest frames
                for cam in active_cams:
                    pkt = self.stream_manager.get_latest_frame(cam.id)
                    if pkt is None:
                        continue
                    m_res = self.motion_detector.analyze_frame(
                        cam.id, pkt.frame, sensitivity=cam.motion_sensitivity
                    )
                    if m_res.motion_detected:
                        motion_active_cams.append(cam)
                        with self._overlay_lock:
                            self._latest_motion[cam.id] = (time.monotonic(), m_res.regions)
                    if m_res.should_trigger_event:
                        self._save_motion_event(cam, pkt.frame, m_res)

                # 2. Motion-prioritized + round-robin YOLO inference
                now = time.monotonic()
                if (now - last_ai_run) >= ai_interval:
                    ai_cams = [c for c in active_cams if c.ai_enabled]
                    if ai_cams:
                        # Prefer cameras with active motion that haven't been scanned in the last 1.0s
                        prioritized = [
                            c
                            for c in motion_active_cams
                            if c.ai_enabled and (now - self._last_ai_per_cam.get(c.id, 0.0)) >= 1.0
                        ]
                        if prioritized:
                            target = prioritized[0]
                        else:
                            target = ai_cams[rr_index % len(ai_cams)]
                            rr_index += 1

                        pkt = self.stream_manager.get_latest_frame(target.id)
                        if pkt is not None:
                            last_ai_run = now
                            self._last_ai_per_cam[target.id] = now
                            d_res = self.ai_detector.detect(target.id, pkt.frame)
                            with self._overlay_lock:
                                self._latest_detections[target.id] = (now, d_res.detections)
                            if d_res.detections:
                                h, w = pkt.frame.shape[:2]
                                zone_alerts = self.zone_analytics.evaluate(
                                    target.id, d_res.detections, w, h
                                )
                                for za in zone_alerts:
                                    self._handle_zone_alert(za)
                            if (
                                d_res.detections
                                and (now - self._last_det_event_at.get(target.id, 0.0)) >= 5.0
                            ):
                                self._last_det_event_at[target.id] = now
                                self._save_detection_events(target, pkt.frame, d_res)

                self._stop_event.wait(0.08)
            except Exception as exc:
                logger.exception("Error in surveillance analysis loop: %s", exc)
                self._stop_event.wait(1.0)

    def _handle_zone_alert(self, za) -> None:
        """Persist line-crossing counters and emit zone/loitering notifications."""
        try:
            if za.alert_type in ("line_entry", "line_exit"):
                with SessionLocal() as db:
                    zone = db.query(CameraZone).filter(CameraZone.id == za.zone_id).first()
                    if zone is not None:
                        if za.alert_type == "line_entry":
                            zone.entry_count += 1
                        else:
                            zone.exit_count += 1
                        db.commit()
            self._persist_notification(
                camera_id=za.camera_id,
                event_type=za.alert_type,
                title=f"{za.alert_type.replace('_', ' ').title()}: {za.zone_name}",
                message=f"{za.label} (track #{za.track_id}) in {za.zone_name}.",
                severity="high" if za.alert_type in ("intrusion", "loitering") else "medium",
            )
        except Exception as exc:
            logger.error("Failed to handle zone alert: %s", exc)

    def _save_motion_event(self, cam: CameraConfig, frame, m_res) -> None:
        try:
            snap_path = self.snapshots.save_snapshot(
                camera_id=cam.id,
                event_type="motion",
                frame=frame,
                motion_regions=m_res.regions,
            )
            file_size = snap_path.stat().st_size if snap_path.exists() else 0
            severity = (
                EventSeverity.HIGH.value
                if m_res.motion_score >= 0.5
                else EventSeverity.LOW.value
            )

            with SessionLocal() as db:
                ev = MotionEvent(
                    camera_id=cam.id,
                    motion_score=m_res.motion_score,
                    region_count=len(m_res.regions),
                    regions_json=json.dumps([r.model_dump() for r in m_res.regions]),
                    severity=severity,
                    detected_at=datetime.now(timezone.utc),
                )
                db.add(ev)
                db.flush()
                db.add(
                    EventSnapshot(
                        camera_id=cam.id,
                        motion_event_id=ev.id,
                        file_path=str(snap_path),
                        file_size_bytes=file_size,
                    )
                )
                db.commit()
                db.refresh(ev)

            self.broadcaster.publish_from_thread(
                {
                    "type": "motion_event",
                    "data": {
                        "id": ev.id,
                        "camera_id": cam.id,
                        "camera_name": cam.name,
                        "motion_score": ev.motion_score,
                        "region_count": ev.region_count,
                        "severity": ev.severity,
                        "detected_at": ev.detected_at.isoformat(),
                    },
                }
            )
            self._persist_notification(
                camera_id=cam.id,
                event_type="motion_detected",
                title=f"Motion on {cam.name}",
                message=f"Motion score {ev.motion_score:.2f} ({ev.region_count} region(s)).",
                severity=severity,
            )
        except Exception as exc:
            logger.error("Failed to save motion event: %s", exc)

    def _save_detection_events(self, cam: CameraConfig, frame, d_res) -> None:
        try:
            snap_path = self.snapshots.save_snapshot(
                camera_id=cam.id,
                event_type="detection",
                frame=frame,
                detections=d_res.detections,
            )
            file_size = snap_path.stat().st_size if snap_path.exists() else 0

            with SessionLocal() as db:
                for det in d_res.detections:
                    severity = (
                        EventSeverity.HIGH.value
                        if det.label == "person"
                        else EventSeverity.MEDIUM.value
                    )
                    ev = DetectionEvent(
                        camera_id=cam.id,
                        label=det.label,
                        confidence=det.confidence,
                        bbox_json=json.dumps(det.bbox.model_dump()),
                        severity=severity,
                        inference_ms=d_res.inference_ms,
                        detected_at=datetime.now(timezone.utc),
                    )
                    db.add(ev)
                    db.flush()
                    db.add(
                        EventSnapshot(
                            camera_id=cam.id,
                            detection_event_id=ev.id,
                            file_path=str(snap_path),
                            file_size_bytes=file_size,
                        )
                    )
                db.commit()

            labels = ", ".join(f"{d.label} ({d.confidence:.0%})" for d in d_res.detections)
            self.broadcaster.publish_from_thread(
                {
                    "type": "detection_event",
                    "data": {
                        "camera_id": cam.id,
                        "camera_name": cam.name,
                        "labels": [d.label for d in d_res.detections],
                        "summary": labels,
                        "inference_ms": d_res.inference_ms,
                        "detected_at": datetime.now(timezone.utc).isoformat(),
                    },
                }
            )
            if d_res.has_person:
                self._persist_notification(
                    camera_id=cam.id,
                    event_type="person_detected",
                    title=f"Person detected on {cam.name}",
                    message=f"AI detected {labels}.",
                    severity="high",
                )
        except Exception as exc:
            logger.error("Failed to save detection event: %s", exc)
