"""Base vehicle detection interface, data classes, and frame annotation helper."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, List, Optional

import cv2
import numpy as np

from ai_engine.core.geometry import BoundingBox, VehicleClass


@dataclass(frozen=True)
class VehicleDetection:
    """Single vehicle detection produced by a detector model."""

    vehicle_class: VehicleClass
    raw_label: str
    confidence: float
    bbox: BoundingBox
    detected_at: datetime
    model_version: str = "unknown"


class BaseVehicleDetector(ABC):
    """Abstract interface decoupling traffic pipeline from specific model licenses."""

    @property
    @abstractmethod
    def model_version(self) -> str:
        """Identifier and license tag of the active vehicle detection model."""

    @abstractmethod
    def detect(
        self,
        frame: np.ndarray,
        detected_at: Optional[datetime] = None,
    ) -> List[VehicleDetection]:
        """Run vehicle detection on a BGR frame and return filtered detections."""


def draw_vehicle_detections(
    frame: np.ndarray,
    detections: Iterable[VehicleDetection],
    track_ids: Optional[List[Optional[str]]] = None,
) -> np.ndarray:
    """Draw labeled vehicle bounding boxes on a copy of the frame."""
    annotated = frame.copy()
    det_list = list(detections)

    for idx, det in enumerate(det_list):
        x1, y1, x2, y2 = det.bbox.as_int_tuple()
        color = (34, 197, 94)  # Emerald green in BGR
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

        tid = (
            f"#{track_ids[idx]} "
            if track_ids and idx < len(track_ids) and track_ids[idx]
            else ""
        )
        label = f"{tid}{det.vehicle_class.value} {det.confidence:.2f}"
        cv2.putText(
            annotated,
            label,
            (x1, max(16, y1 - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2,
            cv2.LINE_AA,
        )

    return annotated


def now_utc() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)
