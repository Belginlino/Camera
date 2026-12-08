"""Phase 2: Multi-Camera Discovery, Streaming, Reconnection & CPU/RAM Benchmark.

Usage:
    # Probe channels 1..8, save active cameras to data/cameras.json, and stream headless for 15s
    python backend/scripts/test_multicam.py --discover --headless --duration 15

    # Show live OpenCV multi-camera grid for all configured active cameras
    python backend/scripts/test_multicam.py --grid

    # Headless 15s benchmark with a forced reconnect on Camera 1
    python backend/scripts/test_multicam.py --headless --duration 15 --test-reconnect
"""

from __future__ import annotations

import argparse
import getpass
import logging
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import DVRConfig  # noqa: E402
from app.services.camera_registry import CameraRegistry  # noqa: E402
from app.services.rtsp_manager import RTSPStreamManager  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("multicam_test")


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


def build_grid(
    manager: RTSPStreamManager,
    camera_ids: list[str],
    tile_w: int = 480,
    tile_h: int = 270,
) -> np.ndarray:
    """Compose a compact OpenCV multi-camera grid from latest frames."""
    count = max(1, len(camera_ids))
    cols = 2 if count <= 4 else 4
    rows = math.ceil(count / cols)

    canvas = np.zeros((rows * tile_h, cols * tile_w, 3), dtype=np.uint8)
    states = {s.camera_id: s for s in manager.get_all_states()}

    for idx, cam_id in enumerate(camera_ids):
        r, c = divmod(idx, cols)
        y0, x0 = r * tile_h, c * tile_w
        packet = manager.get_latest_frame(cam_id)
        state = states.get(cam_id)

        if packet is not None:
            tile = cv2.resize(packet.frame, (tile_w, tile_h))
        else:
            tile = np.full((tile_h, tile_w, 3), 24, dtype=np.uint8)
            status_text = state.status.value if state else "disconnected"
            cv2.putText(
                tile,
                f"{cam_id}: {status_text}",
                (20, tile_h // 2),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (160, 160, 160),
                1,
                cv2.LINE_AA,
            )

        label = (
            f"{state.name} (CH {state.rtsp_channel_code}) | {state.fps:.1f} FPS"
            if state
            else cam_id
        )
        cv2.rectangle(tile, (0, 0), (tile_w, 28), (15, 15, 15), -1)
        cv2.putText(
            tile,
            label,
            (8, 19),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (220, 220, 220),
            1,
            cv2.LINE_AA,
        )
        canvas[y0 : y0 + tile_h, x0 : x0 + tile_w] = tile

    return canvas


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase 2 Multi-Camera DVR Test")
    parser.add_argument(
        "--discover",
        action="store_true",
        help="Probe DVR channels 1..8 and save active channels to data/cameras.json.",
    )
    parser.add_argument(
        "--grid",
        action="store_true",
        help="Display a live multi-camera OpenCV grid.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run without GUI window.",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=15.0,
        help="Duration in seconds for headless benchmark (default: 15s).",
    )
    parser.add_argument(
        "--test-reconnect",
        action="store_true",
        help="Trigger a manual reconnect on the first active camera mid-run.",
    )
    args = parser.parse_args()

    dvr_config = resolve_credentials(DVRConfig.from_env())
    registry = CameraRegistry()
    cameras = registry.load()

    if args.discover or not cameras:
        logger.info("Probing Hikvision DVR channels 1..8 (sub-streams 102..802)...")
        cameras = registry.discover_channels(dvr_config)
        logger.info("Discovered %d active camera(s). Saved to %s", len(cameras), registry.config_path)

    enabled_cameras = [c for c in cameras if c.enabled]
    if not enabled_cameras:
        logger.error("No active/enabled cameras found. Check DVR connection or credentials.")
        return 1

    manager = RTSPStreamManager(dvr_config=dvr_config, queue_size=2)
    manager.start_all(enabled_cameras)
    camera_ids = [c.id for c in enabled_cameras]

    start = time.monotonic()
    last_log = 0.0
    reconnect_triggered = False

    try:
        while True:
            elapsed = time.monotonic() - start
            if not args.grid and elapsed >= args.duration:
                break

            if args.test_reconnect and not reconnect_triggered and elapsed >= 5.0:
                reconnect_triggered = True
                manager.reconnect_camera(camera_ids[0])

            if elapsed - last_log >= 3.0:
                last_log = elapsed
                metrics = manager.get_system_metrics()
                logger.info(
                    "System | proc_cpu=%.1f%% | proc_ram=%.1f MB | sys_cpu=%.1f%% | sys_ram=%.1f%%",
                    metrics["process_cpu_percent"],
                    metrics["process_ram_mb"],
                    metrics["system_cpu_percent"],
                    metrics["system_ram_percent"],
                )
                for st in manager.get_all_states():
                    logger.info(
                        "  %-6s | ch=%s | %-12s | %dx%d | fps=%-5.1f | frames=%-5d | reconnects=%d",
                        st.camera_id,
                        st.rtsp_channel_code,
                        st.status.value,
                        st.width,
                        st.height,
                        st.fps,
                        st.frames_received,
                        st.reconnect_count,
                    )

            if args.grid and not args.headless:
                grid = build_grid(manager, camera_ids)
                cv2.imshow("Hikvision Multi-Camera Grid (Press Q to quit)", grid)
                key = cv2.waitKey(30) & 0xFF
                if key in (ord("q"), 27):
                    break
            else:
                time.sleep(0.1)

    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
    finally:
        manager.stop_all()
        if args.grid and not args.headless:
            cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
