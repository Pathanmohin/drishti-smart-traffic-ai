"""In-memory latest-frame relay for live mobile and camera monitoring without SSD bloat."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
from typing import Dict, List, Optional
import uuid


@dataclass(frozen=True)
class LiveFrameSnapshot:
    """Latest annotated JPEG frame and detection telemetry for one camera."""

    camera_id: uuid.UUID
    camera_code: str
    camera_name: str
    jpeg_bytes: bytes
    vehicle_count: int
    inference_device: str
    inference_ms: float
    detections: List[dict] = field(default_factory=list)
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class LiveStreamRelay:
    """Thread-safe in-memory buffer storing only the newest frame per camera."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._snapshots: Dict[uuid.UUID, LiveFrameSnapshot] = {}

    def publish(self, snapshot: LiveFrameSnapshot) -> None:
        """Store or overwrite the latest frame for a camera."""
        with self._lock:
            self._snapshots[snapshot.camera_id] = snapshot

    def get(self, camera_id: uuid.UUID) -> Optional[LiveFrameSnapshot]:
        """Retrieve latest frame snapshot for a camera."""
        with self._lock:
            return self._snapshots.get(camera_id)

    def list_all(self) -> List[LiveFrameSnapshot]:
        """List latest snapshots sorted by most recent update."""
        with self._lock:
            items = list(self._snapshots.values())
        items.sort(key=lambda s: s.updated_at, reverse=True)
        return items


live_stream_relay = LiveStreamRelay()
