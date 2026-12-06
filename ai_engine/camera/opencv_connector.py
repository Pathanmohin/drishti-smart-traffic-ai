"""OpenCV-based camera connector supporting RTSP streams and local test videos."""

from collections import deque
from datetime import datetime, timezone
import logging
import os
import threading
import time
from typing import Deque, List, Optional

import cv2
import numpy as np

from ai_engine.camera.base import (
    BaseCameraConnector,
    CameraConfig,
    CameraConnectionState,
    CameraHealthSnapshot,
    CameraSourceType,
    FramePacket,
)

logger = logging.getLogger(__name__)


class OpenCVCameraConnector(BaseCameraConnector):
    """Implements RTSP and video file ingestion with throttling, buffering, and reconnects."""

    def __init__(self, config: CameraConfig) -> None:
        super().__init__(config)
        self._capture: Optional[cv2.VideoCapture] = None
        self._lock = threading.Lock()
        self._state = CameraConnectionState.DISCONNECTED
        self._frames_read = 0
        self._reconnect_count = 0
        self._last_frame_at: Optional[datetime] = None
        self._last_error: Optional[str] = None
        self._source_fps: float = max(config.fps_target, 1.0)
        self._last_emit_monotonic: float = 0.0
        self._fps_actual: float = 0.0

        nominal_fps = config.fps_target if config.fps_target > 0 else 15.0
        buffer_capacity = max(
            1, int(round(max(nominal_fps, 1.0) * max(config.ring_buffer_seconds, 1)))
        )
        self._ring_buffer: Deque[FramePacket] = deque(maxlen=buffer_capacity)

    def _configure_ffmpeg_rtsp_options(self) -> None:
        """Set TCP transport and socket timeout for FFmpeg-backed RTSP capture."""
        if self.config.source_type == CameraSourceType.RTSP:
            timeout_us = int(self.config.read_timeout_seconds * 1_000_000)
            os.environ.setdefault(
                "OPENCV_FFMPEG_CAPTURE_OPTIONS",
                f"rtsp_transport;tcp|stimeout;{timeout_us}",
            )

    def connect(self) -> bool:
        """Establish OpenCV VideoCapture connection."""
        with self._lock:
            self._state = CameraConnectionState.CONNECTING
            self._last_error = None
            self._release_capture_locked()

            if not self.config.source:
                self._state = CameraConnectionState.ERROR
                self._last_error = "Camera source path or RTSP URL is empty."
                return False

            if self.config.source_type == CameraSourceType.FILE and not os.path.exists(
                self.config.source
            ):
                self._state = CameraConnectionState.ERROR
                self._last_error = f"Video file not found: {self.config.safe_source}"
                return False

            self._configure_ffmpeg_rtsp_options()
            capture = cv2.VideoCapture(self.config.source)
            if not capture.isOpened():
                capture.release()
                self._state = CameraConnectionState.ERROR
                self._last_error = f"Failed to open stream: {self.config.safe_source}"
                logger.warning(
                    "Camera %s failed to open source %s",
                    self.config.camera_id,
                    self.config.safe_source,
                )
                return False

            # Minimize internal buffer lag on live RTSP streams
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            reported_fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            self._source_fps = reported_fps if reported_fps > 0.1 else 25.0
            self._capture = capture
            self._state = CameraConnectionState.CONNECTED
            logger.info(
                "Connected camera %s (%s) at source FPS %.1f",
                self.config.camera_id,
                self.config.safe_source,
                self._source_fps,
            )
            return True

    def _release_capture_locked(self) -> None:
        if self._capture is not None:
            try:
                self._capture.release()
            finally:
                self._capture = None

    def disconnect(self) -> None:
        """Close active VideoCapture and mark state disconnected."""
        with self._lock:
            self._release_capture_locked()
            self._state = CameraConnectionState.DISCONNECTED
            logger.info("Disconnected camera %s", self.config.camera_id)

    def _resize_if_needed(self, frame: np.ndarray) -> np.ndarray:
        target_w = self.config.resize_width
        if target_w is None or target_w <= 0:
            return frame
        h, w = frame.shape[:2]
        if w <= target_w:
            return frame
        scale = target_w / float(w)
        target_h = max(1, int(round(h * scale)))
        return cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_AREA)

    def read_frame(self) -> Optional[FramePacket]:
        """Read the next frame respecting target FPS throttling and file loop settings."""
        with self._lock:
            if self._capture is None or not self._capture.isOpened():
                return None

            ok, frame = self._capture.read()
            if not ok or frame is None:
                if (
                    self.config.source_type == CameraSourceType.FILE
                    and self.config.loop_file
                ):
                    self._capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, frame = self._capture.read()

                if not ok or frame is None:
                    self._state = CameraConnectionState.ERROR
                    self._last_error = "Stream frame read failed or reached end of stream."
                    return None

            now_mono = time.monotonic()
            min_interval = (
                1.0 / self.config.fps_target if self.config.fps_target > 0 else 0.0
            )
            if (
                self._last_emit_monotonic > 0.0
                and min_interval > 0.0
                and (now_mono - self._last_emit_monotonic) < min_interval
            ):
                # Drop intermediate frames to keep M2 memory and CPU load low
                return None

            if self._last_emit_monotonic > 0.0:
                delta = now_mono - self._last_emit_monotonic
                if delta > 0:
                    self._fps_actual = round(1.0 / delta, 2)
            self._last_emit_monotonic = now_mono

            processed = self._resize_if_needed(frame)
            height, width = processed.shape[:2]
            self._frames_read += 1
            now_utc = datetime.now(timezone.utc)
            self._last_frame_at = now_utc
            self._state = CameraConnectionState.CONNECTED

            packet = FramePacket(
                camera_id=self.config.camera_id,
                frame_index=self._frames_read,
                timestamp_utc=now_utc,
                frame=processed,
                width=width,
                height=height,
                source_fps=self._source_fps,
            )
            self._ring_buffer.append(packet)
            return packet

    def attempt_reconnect(self) -> bool:
        """Increment reconnect counter and attempt re-opening the stream."""
        with self._lock:
            self._reconnect_count += 1
            self._state = CameraConnectionState.RECONNECTING
        return self.connect()

    def get_health(self) -> CameraHealthSnapshot:
        """Return thread-safe stream health snapshot."""
        with self._lock:
            return CameraHealthSnapshot(
                camera_id=self.config.camera_id,
                name=self.config.name,
                state=self._state,
                safe_source=self.config.safe_source,
                frames_read=self._frames_read,
                reconnect_count=self._reconnect_count,
                fps_actual=self._fps_actual,
                last_frame_at=self._last_frame_at,
                last_error=self._last_error,
            )

    def get_buffered_frames(self) -> List[FramePacket]:
        """Return a shallow copy of buffered recent frames."""
        with self._lock:
            return list(self._ring_buffer)


def probe_camera_source(
    source: str,
    source_type: CameraSourceType = CameraSourceType.RTSP,
    timeout_seconds: float = 5.0,
) -> tuple[bool, Optional[str], Optional[dict]]:
    """Perform a short one-shot connectivity and frame-read check on a stream."""
    cfg = CameraConfig(
        camera_id="probe",
        name="probe",
        source=source,
        source_type=source_type,
        fps_target=0.0,  # no throttle on single-frame probe
        resize_width=None,
        read_timeout_seconds=timeout_seconds,
    )
    connector = OpenCVCameraConnector(cfg)
    try:
        if not connector.connect():
            health = connector.get_health()
            return False, health.last_error, None
        packet = connector.read_frame()
        if packet is None:
            health = connector.get_health()
            return False, health.last_error or "Unable to decode video frame.", None
        return True, None, {
            "width": packet.width,
            "height": packet.height,
            "source_fps": packet.source_fps,
        }
    finally:
        connector.disconnect()
