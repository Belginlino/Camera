"""Phase 3: Live AI Person/Object Detection + Motion Detection + Snapshot Test.

Runs sampled YOLO inference (round-robin across active cameras) and OpenCV motion
detection on live Hikvision DVR streams without overloading the CPU.

Usage:
    # Live OpenCV preview with bounding boxes & motion overlays (defaults to all cameras)
    python backend/scripts/test_ai_pipeline.py --camera cam-1

    # Multi-camera sampled AI + motion benchmark (headless, 20 seconds)
    python backend/scripts/test_ai_pipeline.py --headless --duration 20
"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys
import time
from pathlib import Path

import cv2

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import DVRConfig  # noqa: E402
from app.models.events import DetectionResult, MotionResult  # noqa: E402
from app.services.ai_detector import AIDetectorService  # noqa: E402
from app.services.camera_registry import CameraRegistry  # noqa: E402
from app.services.motion_detector import MotionDetectorService  # noqa: E402
from app.services.rtsp_manager import RTSPStreamManager  # noqa: E402
from app.services.snapshot_service import SnapshotService  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("ai_pipeline_test")


def resolve_credentials(config: DVRConfig) -> DVRConfig:
    """Prompt interactively for missing credentials without storing them in code."""
    username = config.username
    password = config.password

    if not username or username == "your_rtsp_username":
        username = input(f"Enter RTSP username for DVR ({config.ip}): ").strip()
    if not password or password == "your_rtsp_password":
        password = getpass.getpass(f"Enter RTSP password for {username}@{config.ip}: ")

    return DVRConfig(
        ip=config.ip,
        rtsp_port=config.rtsp_port,
        username=username,
        password=password,
        default_channel=config.default_channel,
        rtsp_transport=config.rtsp_transport,
        reconnect_delay_seconds=config.reconnect_delay_seconds,
        max_reconnect_delay_seconds=config.max_reconnect_delay_seconds,
        read_timeout_ms=config.read_timeout_ms,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase 3 AI & Motion Detection Test")
    parser.add_argument(
        "--camera",
        default=None,
        help="Optional single camera ID (e.g., cam-1). Defaults to all enabled cameras.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run without OpenCV GUI window.",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=20.0,
        help="Duration in seconds for headless mode (default: 20s).",
    )
    parser.add_argument(
        "--ai-interval",
        type=float,
        default=1.0,
        help="Minimum seconds between YOLO inferences (round-robin across cameras).",
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=0.35,
        help="YOLO confidence threshold (default: 0.35).",
    )
    args = parser.parse_args()

    dvr_config = resolve_credentials(DVRConfig.from_env())
    registry = CameraRegistry()
    cameras = registry.load()
    if not cameras:
        logger.error("No cameras found in %s. Run test_multicam.py --discover first.", registry.config_path)
        return 1

    if args.camera:
        cameras = [c for c in cameras if c.id == args.camera]
        if not cameras:
            logger.error("Camera '%s' not found.", args.camera)
            return 1
    else:
        cameras = [c for c in cameras if c.enabled]

    # Pre-load YOLO model before starting streams
    ai_detector = AIDetectorService(confidence_threshold=args.conf)
    ai_detector.load_model()
    motion_detector = MotionDetectorService()
    snapshots = SnapshotService()

    # Cap per-camera capture FPS slightly to leave headroom for AI inference
    for cam in cameras:
        cam.fps_limit = min(cam.fps_limit, 10)

    manager = RTSPStreamManager(dvr_config=dvr_config, queue_size=2)
    manager.start_all(cameras)

    last_detections: dict[str, DetectionResult] = {}
    last_motion: dict[str, MotionResult] = {}
    last_ai_run = 0.0
    rr_index = 0
    snapshots_saved = 0
    detection_events = 0
    motion_events = 0
    last_detection_snapshot_at: dict[str, float] = {}

    start = time.monotonic()
    last_stats = 0.0

    try:
        while True:
            now = time.monotonic()
            if args.headless and (now - start) >= args.duration:
                break

            # 1. Run lightweight OpenCV motion check on each camera's latest frame
            for cam in cameras:
                pkt = manager.get_latest_frame(cam.id)
                if pkt is None:
                    continue
                m_res = motion_detector.analyze_frame(
                    cam.id, pkt.frame, sensitivity=cam.motion_sensitivity
                )
                last_motion[cam.id] = m_res
                if m_res.should_trigger_event:
                    motion_events += 1
                    path = snapshots.save_snapshot(
                        camera_id=cam.id,
                        event_type="motion",
                        frame=pkt.frame,
                        motion_regions=m_res.regions,
                    )
                    snapshots_saved += 1
                    logger.info(
                        "[%s] MOTION event | score=%.2f | regions=%d | snapshot=%s",
                        cam.id,
                        m_res.motion_score,
                        len(m_res.regions),
                        path.name,
                    )

            # 2. Sampled YOLO inference (round-robin across enabled cameras)
            if (now - last_ai_run) >= args.ai_interval and cameras:
                target_cam = cameras[rr_index % len(cameras)]
                rr_index += 1
                pkt = manager.get_latest_frame(target_cam.id)
                if pkt is not None and target_cam.ai_enabled:
                    last_ai_run = now
                    d_res = ai_detector.detect(target_cam.id, pkt.frame)
                    last_detections[target_cam.id] = d_res
                    if d_res.detections:
                        detection_events += 1
                        labels = ", ".join(
                            f"{d.label}({d.confidence:.2f})" for d in d_res.detections
                        )
                        prev_snap = last_detection_snapshot_at.get(target_cam.id, 0.0)
                        if (now - prev_snap) >= 8.0:
                            last_detection_snapshot_at[target_cam.id] = now
                            path = snapshots.save_snapshot(
                                camera_id=target_cam.id,
                                event_type="detection",
                                frame=pkt.frame,
                                detections=d_res.detections,
                            )
                            snapshots_saved += 1
                            logger.info(
                                "[%s] AI DETECTED (%sms): %s | snapshot=%s",
                                target_cam.id,
                                d_res.inference_ms,
                                labels,
                                path.name,
                            )
                        else:
                            logger.info(
                                "[%s] AI DETECTED (%sms): %s",
                                target_cam.id,
                                d_res.inference_ms,
                                labels,
                            )

            if (now - last_stats) >= 5.0:
                last_stats = now
                metrics = manager.get_system_metrics()
                logger.info(
                    "Stats | proc_cpu=%.1f%% | proc_ram=%.1f MB | sys_cpu=%.1f%% | detections=%d | motion=%d | snapshots=%d",
                    metrics["process_cpu_percent"],
                    metrics["process_ram_mb"],
                    metrics["system_cpu_percent"],
                    detection_events,
                    motion_events,
                    snapshots_saved,
                )

            if not args.headless:
                display_cam = cameras[0]
                pkt = manager.get_latest_frame(display_cam.id)
                if pkt is not None:
                    d_res = last_detections.get(display_cam.id)
                    m_res = last_motion.get(display_cam.id)
                    vis = snapshots.annotate_frame(
                        pkt.frame,
                        detections=d_res.detections if d_res else None,
                        motion_regions=m_res.regions if m_res else None,
                    )
                    inf_txt = f"YOLO: {d_res.inference_ms:.0f}ms" if d_res else "YOLO: pending"
                    cv2.putText(
                        vis,
                        f"{display_cam.name} | {inf_txt} | [Q] Quit",
                        (12, 26),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (240, 240, 240),
                        2,
                        cv2.LINE_AA,
                    )
                    cv2.imshow("AI Surveillance - Phase 3 Test", vis)
                if (cv2.waitKey(30) & 0xFF) in (ord("q"), 27):
                    break
            else:
                time.sleep(0.05)

    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
    finally:
        manager.stop_all()
        if not args.headless:
            cv2.destroyAllWindows()

    logger.info(
        "Phase 3 summary | detection_events=%d | motion_events=%d | snapshots_saved=%d",
        detection_events,
        motion_events,
        snapshots_saved,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
