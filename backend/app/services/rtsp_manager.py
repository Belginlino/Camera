"""Multi-camera RTSP stream manager with bounded queues and controlled reconnection."""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np
import psutil

from app.core.config import DVRConfig
from app.models.camera import CameraConfig, CameraRuntimeState, ConnectionStatus

logger = logging.getLogger(__name__)


@dataclass
class FramePacket:
    """Single captured video frame with capture timestamp."""

    frame: np.ndarray
    captured_at: float


class CameraWorker:
    """Dedicated background thread reading frames from a single Hikvision RTSP stream."""

    def __init__(
        self,
        camera: CameraConfig,
        dvr_config: DVRConfig,
        queue_size: int = 2,
    ) -> None:
        self.camera = camera
        self._dvr_config = dvr_config
        self._frames: deque[FramePacket] = deque(maxlen=max(1, queue_size))
        self._frame_lock = threading.Lock()
        self._state_lock = threading.Lock()

        self._stop_event = threading.Event()
        self._reconnect_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._status = ConnectionStatus.DISCONNECTED
        self._fps = 0.0
        self._width = 0
        self._height = 0
        self._frames_received = 0
        self._reconnect_count = 0
        self._last_error: str | None = None
        self._last_frame_at: float | None = None

    def start(self) -> None:
        """Start the worker thread if not already running."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._reconnect_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name=f"rtsp-{self.camera.id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        """Signal the worker to stop and wait briefly for clean shutdown."""
        self._stop_event.set()
        self._reconnect_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._set_status(ConnectionStatus.DISCONNECTED)

    def trigger_reconnect(self) -> None:
        """Force the worker to drop and re-establish its RTSP connection."""
        logger.info("[%s] Manual reconnect requested", self.camera.id)
        self._reconnect_event.set()

    def get_latest_frame(self) -> FramePacket | None:
        """Return the most recent frame without blocking."""
        with self._frame_lock:
            if not self._frames:
                return None
            return self._frames[-1]

    def get_state(self) -> CameraRuntimeState:
        """Return a thread-safe snapshot of the worker's runtime state."""
        with self._state_lock:
            return CameraRuntimeState(
                camera_id=self.camera.id,
                name=self.camera.name,
                location=self.camera.location,
                channel=self.camera.channel,
                rtsp_channel_code=self.camera.rtsp_channel_code,
                enabled=self.camera.enabled,
                status=self._status,
                fps=round(self._fps, 2),
                width=self._width,
                height=self._height,
                frames_received=self._frames_received,
                reconnect_count=self._reconnect_count,
                last_error=self._last_error,
                last_frame_at=self._last_frame_at,
            )

    def _set_status(self, status: ConnectionStatus, error: str | None = None) -> None:
        with self._state_lock:
            self._status = status
            if error is not None:
                self._last_error = error

    def _open_capture(self) -> cv2.VideoCapture | None:
        timeout_ms = self._dvr_config.read_timeout_ms
        timeout_us = max(timeout_ms, 1000) * 1000
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
            f"rtsp_transport;{self._dvr_config.rtsp_transport}|stimeout;{timeout_us}"
        )

        open_prop = getattr(
            cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC", getattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MS", None)
        )
        read_prop = getattr(
            cv2, "CAP_PROP_READ_TIMEOUT_MSEC", getattr(cv2, "CAP_PROP_READ_TIMEOUT_MS", None)
        )
        params: list[int] = []
        if open_prop is not None:
            params.extend([open_prop, timeout_ms])
        if read_prop is not None:
            params.extend([read_prop, timeout_ms])

        rtsp_url = self._dvr_config.build_rtsp_url(self.camera.rtsp_channel_code)
        cap = (
            cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG, params)
            if params
            else cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
        )
        if hasattr(cv2, "CAP_PROP_BUFFERSIZE"):
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)

        if not cap.isOpened():
            cap.release()
            return None
        return cap

    def _run_loop(self) -> None:
        cap: cv2.VideoCapture | None = None
        backoff = self._dvr_config.reconnect_delay_seconds
        max_backoff = self._dvr_config.max_reconnect_delay_seconds
        has_connected_before = False

        fps_window_start = time.monotonic()
        fps_window_frames = 0
        # 25+ means native DVR rate (no artificial sleep/drop)
        enforce_cap = self.camera.fps_limit < 25
        min_frame_interval = 1.0 / max(1, self.camera.fps_limit)
        last_kept_at = 0.0

        try:
            while not self._stop_event.is_set():
                if self._reconnect_event.is_set():
                    self._reconnect_event.clear()
                    if cap is not None:
                        cap.release()
                        cap = None
                    self._set_status(ConnectionStatus.RECONNECTING, "Manual reconnect")

                if cap is None:
                    self._set_status(
                        ConnectionStatus.RECONNECTING
                        if has_connected_before
                        else ConnectionStatus.CONNECTING
                    )
                    cap = self._open_capture()
                    if cap is None:
                        with self._state_lock:
                            self._reconnect_count += 1
                            self._status = ConnectionStatus.ERROR
                            self._last_error = "Failed to open RTSP stream"
                        logger.warning(
                            "[%s] Failed to open ch=%s. Retrying in %.1fs",
                            self.camera.id,
                            self.camera.rtsp_channel_code,
                            backoff,
                        )
                        self._stop_event.wait(backoff)
                        backoff = min(backoff * 1.5, max_backoff)
                        continue

                    if has_connected_before:
                        with self._state_lock:
                            self._reconnect_count += 1
                    has_connected_before = True
                    backoff = self._dvr_config.reconnect_delay_seconds
                    with self._state_lock:
                        self._status = ConnectionStatus.CONNECTED
                        self._last_error = None
                        self._width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                        self._height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    logger.info(
                        "[%s] Connected ch=%s (%dx%d)",
                        self.camera.id,
                        self.camera.rtsp_channel_code,
                        self._width,
                        self._height,
                    )

                ret, frame = cap.read()
                if not ret or frame is None:
                    logger.warning("[%s] Frame read failed; reconnecting", self.camera.id)
                    cap.release()
                    cap = None
                    self._set_status(ConnectionStatus.RECONNECTING, "Stream read timeout/drop")
                    self._stop_event.wait(backoff)
                    backoff = min(backoff * 1.5, max_backoff)
                    continue

                now = time.monotonic()
                # Respect per-camera fps_limit when below native DVR rate
                if enforce_cap and (now - last_kept_at < min_frame_interval):
                    continue
                last_kept_at = now

                h, w = frame.shape[:2]
                with self._frame_lock:
                    self._frames.append(FramePacket(frame=frame, captured_at=time.time()))

                fps_window_frames += 1
                if now - fps_window_start >= 1.0:
                    current_fps = fps_window_frames / (now - fps_window_start)
                    fps_window_frames = 0
                    fps_window_start = now
                else:
                    current_fps = None

                with self._state_lock:
                    self._frames_received += 1
                    self._width = w
                    self._height = h
                    self._last_frame_at = time.time()
                    if current_fps is not None:
                        self._fps = current_fps
        finally:
            if cap is not None:
                cap.release()


class RTSPStreamManager:
    """Coordinates multiple CameraWorker instances without duplicate connections."""

    def __init__(self, dvr_config: DVRConfig, queue_size: int = 2) -> None:
        self._dvr_config = dvr_config
        self._queue_size = queue_size
        self._workers: dict[str, CameraWorker] = {}
        self._lock = threading.Lock()
        self._process = psutil.Process(os.getpid())
        # Prime cpu_percent so subsequent calls return accurate deltas
        self._process.cpu_percent(interval=None)

    def start_camera(self, camera: CameraConfig) -> CameraRuntimeState:
        """Start streaming a camera, preventing duplicate connections."""
        if not camera.enabled:
            return CameraRuntimeState(
                camera_id=camera.id,
                name=camera.name,
                location=camera.location,
                channel=camera.channel,
                rtsp_channel_code=camera.rtsp_channel_code,
                enabled=False,
                status=ConnectionStatus.DISABLED,
            )

        with self._lock:
            existing = self._workers.get(camera.id)
            if existing is not None:
                return existing.get_state()

            for other_id, worker in self._workers.items():
                if worker.camera.channel == camera.channel:
                    raise ValueError(
                        f"DVR channel {camera.channel} is already active under '{other_id}'."
                    )

            worker = CameraWorker(
                camera=camera,
                dvr_config=self._dvr_config,
                queue_size=self._queue_size,
            )
            self._workers[camera.id] = worker
            worker.start()
            return worker.get_state()

    def stop_camera(self, camera_id: str) -> bool:
        """Stop and remove a camera worker."""
        with self._lock:
            worker = self._workers.pop(camera_id, None)
        if worker is None:
            return False
        worker.stop()
        return True

    def reconnect_camera(self, camera_id: str) -> bool:
        """Trigger reconnection on an active camera worker."""
        with self._lock:
            worker = self._workers.get(camera_id)
        if worker is None:
            return False
        worker.trigger_reconnect()
        return True

    def start_all(self, cameras: list[CameraConfig]) -> list[CameraRuntimeState]:
        """Start all enabled cameras."""
        return [self.start_camera(cam) for cam in cameras if cam.enabled]

    def stop_all(self) -> None:
        """Stop all active camera workers cleanly."""
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for worker in workers:
            worker.stop()

    def get_latest_frame(self, camera_id: str) -> FramePacket | None:
        """Fetch the latest frame for a camera."""
        with self._lock:
            worker = self._workers.get(camera_id)
        if worker is None:
            return None
        return worker.get_latest_frame()

    def get_all_states(self) -> list[CameraRuntimeState]:
        """Return runtime states for all active workers."""
        with self._lock:
            workers = list(self._workers.values())
        return [w.get_state() for w in workers]

    def get_system_metrics(self) -> dict[str, float | bool | str | None]:
        """Return process and system CPU, RAM, and optional GPU usage."""
        mem_info = self._process.memory_info()
        vm = psutil.virtual_memory()
        metrics: dict[str, float | bool | str | None] = {
            "process_cpu_percent": round(self._process.cpu_percent(interval=None), 1),
            "process_ram_mb": round(mem_info.rss / (1024 * 1024), 1),
            "system_cpu_percent": round(psutil.cpu_percent(interval=None), 1),
            "system_ram_percent": round(vm.percent, 1),
            "gpu_available": False,
            "gpu_name": None,
            "gpu_memory_used_mb": 0.0,
        }
        try:
            import torch

            if torch.cuda.is_available():
                metrics["gpu_available"] = True
                metrics["gpu_name"] = torch.cuda.get_device_name(0)
                metrics["gpu_memory_used_mb"] = round(
                    torch.cuda.memory_allocated(0) / (1024 * 1024), 1
                )
        except Exception:
            pass
        return metrics
