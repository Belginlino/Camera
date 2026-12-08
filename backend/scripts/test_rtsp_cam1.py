"""Phase 1: Minimal Hikvision DVR RTSP Connection, Live Preview & Reconnection Test.

Usage:
    # Live OpenCV window (default: Channel 102 - Camera 1 sub-stream)
    python backend/scripts/test_rtsp_cam1.py

    # Headless verification (e.g., 10 seconds) with reconnect test
    python backend/scripts/test_rtsp_cam1.py --headless --duration 10 --test-reconnect

    # Override channel (e.g., 101 for Camera 1 main stream)
    python backend/scripts/test_rtsp_cam1.py --channel 101
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
import time
from pathlib import Path

import cv2

# Ensure backend/ is on sys.path when invoked directly
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import DVRConfig  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("rtsp_test")


def configure_ffmpeg_rtsp(transport: str, timeout_ms: int) -> None:
    """Configure OpenCV's FFmpeg backend for reliable RTSP over Wi-Fi."""
    timeout_us = max(timeout_ms, 1000) * 1000
    # rtsp_transport;tcp avoids UDP packet loss on Wi-Fi; stimeout sets socket I/O timeout
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
        f"rtsp_transport;{transport}|stimeout;{timeout_us}"
    )


def open_rtsp_stream(rtsp_url: str, masked_url: str, timeout_ms: int) -> cv2.VideoCapture | None:
    """Attempt to open an RTSP stream via OpenCV FFmpeg backend."""
    logger.info("Connecting to RTSP stream: %s", masked_url)

    open_timeout_prop = getattr(
        cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC", getattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MS", None)
    )
    read_timeout_prop = getattr(
        cv2, "CAP_PROP_READ_TIMEOUT_MSEC", getattr(cv2, "CAP_PROP_READ_TIMEOUT_MS", None)
    )

    capture_params: list[int] = []
    if open_timeout_prop is not None:
        capture_params.extend([open_timeout_prop, timeout_ms])
    if read_timeout_prop is not None:
        capture_params.extend([read_timeout_prop, timeout_ms])

    if capture_params:
        cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG, capture_params)
    else:
        cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)

    # Reduce internal buffering to keep live latency low
    if hasattr(cv2, "CAP_PROP_BUFFERSIZE"):
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)

    if not cap.isOpened():
        logger.error("Failed to open RTSP stream: %s", masked_url)
        cap.release()
        return None

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    logger.info(
        "Connected successfully | resolution=%dx%d | reported_fps=%.1f",
        width,
        height,
        fps,
    )
    return cap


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


def draw_overlay(
    frame,
    channel: str,
    fps_actual: float,
    frame_count: int,
    reconnect_count: int,
) -> None:
    """Draw minimal diagnostic overlay on the live preview frame."""
    h, w = frame.shape[:2]
    lines = [
        f"Hikvision DVR | CH {channel} | {w}x{h} | {fps_actual:.1f} FPS",
        f"Frames: {frame_count} | Reconnects: {reconnect_count} | [R] Reconnect  [Q] Quit",
    ]
    cv2.rectangle(frame, (8, 8), (min(w - 8, 560), 62), (20, 20, 20), -1)
    cv2.putText(
        frame,
        lines[0],
        (16, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (220, 220, 220),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        frame,
        lines[1],
        (16, 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.48,
        (160, 200, 160),
        1,
        cv2.LINE_AA,
    )


def run_stream_test(
    config: DVRConfig,
    channel: str,
    headless: bool,
    duration: float | None,
    test_reconnect: bool,
) -> int:
    """Run the RTSP capture loop with automatic reconnection."""
    configure_ffmpeg_rtsp(config.rtsp_transport, config.read_timeout_ms)
    rtsp_url = config.build_rtsp_url(channel)
    masked_url = config.masked_rtsp_url(channel)

    cap: cv2.VideoCapture | None = None
    reconnect_attempts = 0
    successful_reconnects = 0
    total_frames = 0
    backoff = config.reconnect_delay_seconds
    start_time = time.monotonic()
    fps_window_start = start_time
    fps_window_frames = 0
    fps_actual = 0.0
    forced_reconnect_done = False

    window_name = f"Hikvision DVR - Channel {channel}"

    try:
        while True:
            elapsed = time.monotonic() - start_time
            if duration is not None and elapsed >= duration:
                logger.info("Reached target duration (%.1fs). Stopping.", duration)
                break

            if cap is None:
                cap = open_rtsp_stream(rtsp_url, masked_url, config.read_timeout_ms)
                if cap is None:
                    reconnect_attempts += 1
                    logger.warning(
                        "Reconnect attempt #%d failed. Retrying in %.1fs...",
                        reconnect_attempts,
                        backoff,
                    )
                    time.sleep(backoff)
                    backoff = min(backoff * 1.5, config.max_reconnect_delay_seconds)
                    continue

                # Reset backoff on successful connection
                if reconnect_attempts > 0:
                    successful_reconnects += 1
                    logger.info(
                        "Stream reconnected successfully (total reconnects=%d).",
                        successful_reconnects,
                    )
                backoff = config.reconnect_delay_seconds

            ret, frame = cap.read()
            if not ret or frame is None:
                logger.warning("Frame read failed (stream disconnected or timed out). Releasing...")
                cap.release()
                cap = None
                reconnect_attempts += 1
                time.sleep(backoff)
                backoff = min(backoff * 1.5, config.max_reconnect_delay_seconds)
                continue

            total_frames += 1
            fps_window_frames += 1
            now = time.monotonic()
            if now - fps_window_start >= 1.0:
                fps_actual = fps_window_frames / (now - fps_window_start)
                fps_window_frames = 0
                fps_window_start = now
                if headless:
                    h, w = frame.shape[:2]
                    logger.info(
                        "Streaming | ch=%s | %dx%d | fps=%.1f | frames=%d",
                        channel,
                        w,
                        h,
                        fps_actual,
                        total_frames,
                    )

            # Optional automated disconnect/reconnect verification
            if test_reconnect and not forced_reconnect_done and total_frames >= 30:
                forced_reconnect_done = True
                logger.info("Simulating camera disconnection to test reconnection logic...")
                cap.release()
                cap = None
                reconnect_attempts += 1
                time.sleep(1.0)
                continue

            if not headless:
                draw_overlay(frame, channel, fps_actual, total_frames, successful_reconnects)
                cv2.imshow(window_name, frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):  # q or ESC
                    logger.info("User requested exit.")
                    break
                if key == ord("r"):
                    logger.info("Manual reconnect triggered by user [R].")
                    cap.release()
                    cap = None
                    reconnect_attempts += 1
                    time.sleep(0.5)

    except KeyboardInterrupt:
        logger.info("Interrupted by user (Ctrl+C).")
    finally:
        if cap is not None:
            cap.release()
        if not headless:
            cv2.destroyAllWindows()

    logger.info(
        "Test summary | channel=%s | total_frames=%d | reconnects=%d",
        channel,
        total_frames,
        successful_reconnects,
    )
    return 0 if total_frames > 0 else 1


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Phase 1 Hikvision DVR RTSP connection & live preview test."
    )
    parser.add_argument(
        "--channel",
        default=None,
        help="Hikvision channel ID (e.g., 102 for Cam 1 sub-stream, 101 for main stream).",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run without OpenCV GUI window (useful for automated checks).",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Optional run duration in seconds before exiting.",
    )
    parser.add_argument(
        "--test-reconnect",
        action="store_true",
        help="Simulate a stream drop after 30 frames to verify automatic reconnection.",
    )
    return parser.parse_args()


def main() -> int:
    """Entry point."""
    args = parse_args()
    config = resolve_credentials(DVRConfig.from_env())
    channel = args.channel or config.default_channel
    return run_stream_test(
        config=config,
        channel=channel,
        headless=args.headless,
        duration=args.duration,
        test_reconnect=args.test_reconnect,
    )


if __name__ == "__main__":
    raise SystemExit(main())
