"""Shared bounding-box geometry, vehicle classes, and crop helpers."""

from dataclasses import dataclass
from enum import Enum
from typing import Tuple

import numpy as np


class VehicleClass(str, Enum):
    """Normalized vehicle categories tailored for Indian traffic."""

    CAR = "car"
    MOTORCYCLE = "motorcycle"
    SCOOTER = "scooter"
    BUS = "bus"
    TRUCK = "truck"
    AUTO_RICKSHAW = "auto_rickshaw"
    OTHER = "other"


@dataclass(frozen=True)
class BoundingBox:
    """Axis-aligned pixel bounding box [x1, y1, x2, y2]."""

    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> Tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    @property
    def bottom_center(self) -> Tuple[float, float]:
        """Ground contact proxy point useful for stop-line and zebra-crossing checks."""
        return ((self.x1 + self.x2) / 2.0, self.y2)

    def as_int_tuple(self) -> Tuple[int, int, int, int]:
        return (int(round(self.x1)), int(round(self.y1)), int(round(self.x2)), int(round(self.y2)))

    def as_dict(self) -> dict[str, float]:
        return {"x1": round(self.x1, 2), "y1": round(self.y1, 2), "x2": round(self.x2, 2), "y2": round(self.y2, 2)}

    def iou(self, other: "BoundingBox") -> float:
        """Compute Intersection-over-Union with another BoundingBox."""
        ix1 = max(self.x1, other.x1)
        iy1 = max(self.y1, other.y1)
        ix2 = min(self.x2, other.x2)
        iy2 = min(self.y2, other.y2)
        inter_w = max(0.0, ix2 - ix1)
        inter_h = max(0.0, iy2 - iy1)
        inter_area = inter_w * inter_h
        if inter_area <= 0.0:
            return 0.0
        union = self.area + other.area - inter_area
        return inter_area / union if union > 0.0 else 0.0

    def clamp(self, frame_width: int, frame_height: int) -> "BoundingBox":
        """Clamp coordinates cleanly within frame dimensions."""
        return BoundingBox(
            x1=max(0.0, min(self.x1, float(frame_width))),
            y1=max(0.0, min(self.y1, float(frame_height))),
            x2=max(0.0, min(self.x2, float(frame_width))),
            y2=max(0.0, min(self.y2, float(frame_height))),
        )

    def crop(self, frame: np.ndarray, padding: int = 0) -> np.ndarray:
        """Extract image crop from a BGR numpy frame with optional pixel padding."""
        h, w = frame.shape[:2]
        x1 = max(0, int(round(self.x1)) - padding)
        y1 = max(0, int(round(self.y1)) - padding)
        x2 = min(w, int(round(self.x2)) + padding)
        y2 = min(h, int(round(self.y2)) + padding)
        if x2 <= x1 or y2 <= y1:
            return frame[0:0, 0:0]
        return frame[y1:y2, x1:x2].copy()
