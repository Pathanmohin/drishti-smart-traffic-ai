"""Multi-camera background stream manager with automatic reconnection and health tracking."""

import logging
import threading
import time
from typing import Callable, Dict, List, Optional

from ai_engine.camera.base import (
    BaseCameraConnector,
    CameraConfig,
    CameraConnectionState,
    CameraHealthSnapshot,
    FramePacket,
)
from ai_engine.camera.opencv_connector import OpenCVCameraConnector

logger = logging.getLogger(__name__)

FrameCallback = Callable[[FramePacket], None]


class _ManagedStream:
    """Internal worker thread wrapper for a single camera connector."""

    def __init__(
        self,
        connector: BaseCameraConnector,
        on_frame: Optional[FrameCallback] = None,
    ) -> None:
        self.connector = connector
        self.on_frame = on_frame
        self.stop_event = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.latest_frame: Optional[FramePacket] = None
        self._frame_lock = threading.Lock()

    def start(self) -> None:
        self.thread = threading.Thread(
            target=self._run,
            name=f"cam-worker-{self.connector.config.camera_id}",
            daemon=True,
        )
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=3.0)
        self.connector.disconnect()

    def get_latest_frame(self) -> Optional[FramePacket]:
        with self._frame_lock:
            return self.latest_frame

    def _run(self) -> None:
        cfg = self.connector.config
        connected = self.connector.connect()
        attempts = 0

        while not self.stop_event.is_set():
            if not connected:
                if cfg.max_reconnect_attempts > 0 and attempts >= cfg.max_reconnect_attempts:
                    logger.error(
                        "Camera %s exceeded max reconnect attempts (%d).",
                        cfg.camera_id,
                        cfg.max_reconnect_attempts,
                    )
                    break
                attempts += 1
                if self.stop_event.wait(cfg.reconnect_delay_seconds):
                    break
                connected = (
                    self.connector.attempt_reconnect()
                    if isinstance(self.connector, OpenCVCameraConnector)
                    else self.connector.connect()
                )
                continue

            attempts = 0
            packet = self.connector.read_frame()
            if packet is not None:
                with self._frame_lock:
                    self.latest_frame = packet
                if self.on_frame is not None:
                    try:
                        self.on_frame(packet)
                    except Exception:
                        logger.exception(
                            "Frame callback failed for camera %s", cfg.camera_id
                        )
            else:
                health = self.connector.get_health()
                if health.state == CameraConnectionState.ERROR:
                    connected = False
                    continue
                # Brief sleep while throttled so CPU stays cool on M2
                time.sleep(0.01)


class CameraStreamManager:
    """Coordinates multiple active camera workers and exposes stream health."""

    def __init__(self) -> None:
        self._streams: Dict[str, _ManagedStream] = {}
        self._lock = threading.Lock()

    def start_camera(
        self,
        config: CameraConfig,
        on_frame: Optional[FrameCallback] = None,
    ) -> None:
        """Start background ingestion for a camera, replacing any existing worker."""
        self.stop_camera(config.camera_id)
        connector = OpenCVCameraConnector(config)
        managed = _ManagedStream(connector=connector, on_frame=on_frame)
        with self._lock:
            self._streams[config.camera_id] = managed
        managed.start()

    def stop_camera(self, camera_id: str) -> None:
        """Stop ingestion for a specific camera ID if running."""
        with self._lock:
            managed = self._streams.pop(camera_id, None)
        if managed is not None:
            managed.stop()

    def stop_all(self) -> None:
        """Stop all active camera streams cleanly."""
        with self._lock:
            streams = list(self._streams.values())
            self._streams.clear()
        for managed in streams:
            managed.stop()

    def get_health(self, camera_id: str) -> Optional[CameraHealthSnapshot]:
        """Return health telemetry for one camera."""
        with self._lock:
            managed = self._streams.get(camera_id)
        return managed.connector.get_health() if managed else None

    def list_health(self) -> List[CameraHealthSnapshot]:
        """Return health telemetry for all managed cameras."""
        with self._lock:
            streams = list(self._streams.values())
        return [m.connector.get_health() for m in streams]

    def get_latest_frame(self, camera_id: str) -> Optional[FramePacket]:
        """Return the most recent sampled frame for a camera."""
        with self._lock:
            managed = self._streams.get(camera_id)
        return managed.get_latest_frame() if managed else None

    def get_buffered_frames(self, camera_id: str) -> List[FramePacket]:
        """Return buffered pre-event frames for evidence clip creation."""
        with self._lock:
            managed = self._streams.get(camera_id)
        return managed.connector.get_buffered_frames() if managed else []
