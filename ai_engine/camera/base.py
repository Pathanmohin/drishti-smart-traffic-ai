"""Base interfaces, data models, and credential-masking helpers for camera ingestion."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional
from urllib.parse import urlparse, urlunparse

import numpy as np


class CameraSourceType(str, Enum):
    """Supported video input source types."""

    RTSP = "rtsp"
    FILE = "file"
    ONVIF = "onvif"
    WEBCAM = "webcam"


class CameraConnectionState(str, Enum):
    """Lifecycle connection states for camera stream monitoring."""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    ERROR = "error"


def mask_stream_credentials(source: str) -> str:
    """Redact username and password from RTSP/HTTP URLs before logging or returning."""
    if not source:
        return ""
    parsed = urlparse(source)
    if parsed.scheme and parsed.netloc and ("@" in parsed.netloc):
        _, host_part = parsed.netloc.rsplit("@", 1)
        masked_netloc = f"***:***@{host_part}"
        return urlunparse(parsed._replace(netloc=masked_netloc))
    return source


@dataclass(frozen=True)
class CameraConfig:
    """Configuration for a single camera or local test video feed."""

    camera_id: str
    name: str
    source: str
    source_type: CameraSourceType = CameraSourceType.RTSP
    fps_target: float = 5.0
    resize_width: Optional[int] = 1280
    reconnect_delay_seconds: float = 5.0
    read_timeout_seconds: float = 10.0
    max_reconnect_attempts: int = 0  # 0 means retry indefinitely until stopped
    ring_buffer_seconds: int = 4
    loop_file: bool = False

    @property
    def safe_source(self) -> str:
        """Return credential-masked source string safe for logs."""
        return mask_stream_credentials(self.source)


@dataclass
class FramePacket:
    """Single extracted video frame with synchronized metadata."""

    camera_id: str
    frame_index: int
    timestamp_utc: datetime
    frame: np.ndarray
    width: int
    height: int
    source_fps: float


@dataclass
class CameraHealthSnapshot:
    """Point-in-time stream health telemetry for monitoring dashboards."""

    camera_id: str
    name: str
    state: CameraConnectionState
    safe_source: str
    frames_read: int = 0
    reconnect_count: int = 0
    fps_actual: float = 0.0
    last_frame_at: Optional[datetime] = None
    last_error: Optional[str] = None
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class BaseCameraConnector(ABC):
    """Abstract camera connector enabling brand-agnostic stream integration."""

    def __init__(self, config: CameraConfig) -> None:
        self.config = config

    @abstractmethod
    def connect(self) -> bool:
        """Open connection to the configured camera or video source."""

    @abstractmethod
    def disconnect(self) -> None:
        """Release camera resources cleanly."""

    @abstractmethod
    def read_frame(self) -> Optional[FramePacket]:
        """Read and return the next sampled frame, or None on timeout/EOS."""

    @abstractmethod
    def get_health(self) -> CameraHealthSnapshot:
        """Return current connection state and stream metrics."""

    @abstractmethod
    def get_buffered_frames(self) -> List[FramePacket]:
        """Return recent frames held in the memory ring buffer for evidence clips."""
