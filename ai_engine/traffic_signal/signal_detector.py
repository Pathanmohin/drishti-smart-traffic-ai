"""Traffic signal state detection via calibrated lamp ROI and external controller adapters."""

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Deque, Optional

import cv2
import numpy as np

from ai_engine.core.geometry import BoundingBox


class SignalState(str, Enum):
    """Traffic light phases."""

    RED = "RED"
    AMBER = "AMBER"
    GREEN = "GREEN"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class SignalObservation:
    """Verified or unverified traffic signal phase with synchronized timestamp."""

    state: SignalState
    confidence: float
    verified: bool
    source: str  # vision_roi, controller_api, unknown
    observed_at: datetime
    roi_bbox: Optional[BoundingBox] = None


class BaseSignalStateProvider(ABC):
    """Interface supporting both vision-based lamp detection and traffic controller APIs."""

    @abstractmethod
    def get_signal_state(
        self,
        frame: np.ndarray,
        timestamp_utc: Optional[datetime] = None,
    ) -> SignalObservation:
        """Determine current traffic signal state and whether it is verified."""


class HSVSignalLampDetector(BaseSignalStateProvider):
    """
    Detects traffic signal lamp color inside a calibrated traffic_signal_roi
    with temporal consensus so flickering or glare never produces false RED states.
    """

    def __init__(
        self,
        signal_roi: BoundingBox,
        *,
        min_active_ratio: float = 0.04,
        min_margin_ratio: float = 1.4,
        consensus_frames: int = 2,
    ) -> None:
        self.signal_roi = signal_roi
        self.min_active_ratio = min_active_ratio
        self.min_margin_ratio = min_margin_ratio
        self.consensus_frames = max(1, consensus_frames)
        self._recent_states: Deque[SignalState] = deque(maxlen=self.consensus_frames)

    def get_signal_state(
        self,
        frame: np.ndarray,
        timestamp_utc: Optional[datetime] = None,
    ) -> SignalObservation:
        ts = timestamp_utc or datetime.now(timezone.utc)
        if frame is None or frame.size == 0:
            return SignalObservation(
                state=SignalState.UNKNOWN,
                confidence=0.0,
                verified=False,
                source="vision_roi",
                observed_at=ts,
                roi_bbox=self.signal_roi,
            )

        h, w = frame.shape[:2]
        clamped = self.signal_roi.clamp(w, h)
        crop = clamped.crop(frame)
        if crop.size == 0 or crop.shape[0] < 12 or crop.shape[1] < 8:
            return SignalObservation(
                state=SignalState.UNKNOWN,
                confidence=0.0,
                verified=False,
                source="vision_roi",
                observed_at=ts,
                roi_bbox=clamped,
            )

        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        total_pixels = float(crop.shape[0] * crop.shape[1])

        # Red wraps around hue 0 and 180 in OpenCV HSV
        red_mask_1 = cv2.inRange(hsv, np.array([0, 120, 120]), np.array([10, 255, 255]))
        red_mask_2 = cv2.inRange(hsv, np.array([168, 120, 120]), np.array([180, 255, 255]))
        red_ratio = float(cv2.countNonZero(cv2.bitwise_or(red_mask_1, red_mask_2))) / total_pixels

        amber_mask = cv2.inRange(hsv, np.array([15, 120, 120]), np.array([34, 255, 255]))
        amber_ratio = float(cv2.countNonZero(amber_mask)) / total_pixels

        green_mask = cv2.inRange(hsv, np.array([40, 100, 100]), np.array([92, 255, 255]))
        green_ratio = float(cv2.countNonZero(green_mask)) / total_pixels

        scores = {
            SignalState.RED: red_ratio,
            SignalState.AMBER: amber_ratio,
            SignalState.GREEN: green_ratio,
        }
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        best_state, best_ratio = ranked[0]
        second_ratio = ranked[1][1]

        # Must exceed minimum illuminated ratio and clearly dominate runner-up lamp
        if best_ratio < self.min_active_ratio or (
            second_ratio > 0 and best_ratio < second_ratio * self.min_margin_ratio
        ):
            self._recent_states.append(SignalState.UNKNOWN)
            return SignalObservation(
                state=SignalState.UNKNOWN,
                confidence=0.0,
                verified=False,
                source="vision_roi",
                observed_at=ts,
                roi_bbox=clamped,
            )

        self._recent_states.append(best_state)
        consensus_met = (
            len(self._recent_states) >= self.consensus_frames
            and all(s == best_state for s in self._recent_states)
        )
        conf = min(0.99, round(best_ratio / max(best_ratio + second_ratio, 1e-5), 4))

        return SignalObservation(
            state=best_state,
            confidence=conf,
            verified=consensus_met,
            source="vision_roi",
            observed_at=ts,
            roi_bbox=clamped,
        )


class ControllerSignalFeedAdapter(BaseSignalStateProvider):
    """Adapter for an authorized traffic signal controller API feed."""

    def __init__(self) -> None:
        self._state = SignalState.UNKNOWN
        self._updated_at: Optional[datetime] = None

    def update_from_controller(self, state: SignalState, timestamp_utc: datetime) -> None:
        self._state = state
        self._updated_at = timestamp_utc

    def get_signal_state(
        self,
        frame: np.ndarray,
        timestamp_utc: Optional[datetime] = None,
    ) -> SignalObservation:
        ts = timestamp_utc or datetime.now(timezone.utc)
        if self._updated_at is None or self._state == SignalState.UNKNOWN:
            return SignalObservation(
                state=SignalState.UNKNOWN,
                confidence=0.0,
                verified=False,
                source="controller_api",
                observed_at=ts,
            )
        age = abs((ts - self._updated_at).total_seconds())
        verified = age <= 2.0
        return SignalObservation(
            state=self._state if verified else SignalState.UNKNOWN,
            confidence=1.0 if verified else 0.0,
            verified=verified,
            source="controller_api",
            observed_at=self._updated_at,
        )
