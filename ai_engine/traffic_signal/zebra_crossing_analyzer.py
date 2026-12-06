"""Zebra-crossing intrusion and pedestrian safety violation analyzer (Module 6)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Set

from ai_engine.core.geometry import BoundingBox
from ai_engine.tracking.bytetrack_tracker import TrackedVehicle
from ai_engine.traffic_signal.geometry_rules import Point2D, point_in_polygon
from ai_engine.traffic_signal.signal_detector import SignalObservation, SignalState


@dataclass(frozen=True)
class ZebraCrossingConfig:
    """Configurable zebra-crossing polygon and enforcement rules."""

    name: str
    polygon_points: List[Point2D]
    min_dwell_frames: int = 3
    require_red_signal: bool = True


@dataclass(frozen=True)
class ZebraCrossingViolationEvent:
    """Detected zebra-crossing intrusion with pedestrian and review metadata."""

    camera_id: str
    tracking_id: str
    region_name: str
    detected_at: datetime
    vehicle_bbox: BoundingBox
    plate_text: Optional[str]
    signal_state: SignalState
    dwell_frames: int
    pedestrian_present: bool
    confidence: float
    requires_manual_review: bool
    reason: str


class ZebraCrossingAnalyzer:
    """Detects vehicles obstructing or encroaching on a calibrated zebra crossing."""

    def __init__(
        self,
        camera_id: str,
        config: ZebraCrossingConfig,
    ) -> None:
        self.camera_id = camera_id
        self.config = config
        self._dwell_counts: Dict[str, int] = {}
        self._triggered_tracks: Set[str] = set()

    def _count_pedestrians_in_region(
        self, pedestrian_boxes: Optional[List[BoundingBox]]
    ) -> int:
        if not pedestrian_boxes:
            return 0
        count = 0
        for pbox in pedestrian_boxes:
            if point_in_polygon(pbox.bottom_center, self.config.polygon_points):
                count += 1
        return count

    def evaluate_tracks(
        self,
        *,
        tracks: List[TrackedVehicle],
        timestamp_utc: datetime,
        signal_obs: Optional[SignalObservation] = None,
        pedestrian_boxes: Optional[List[BoundingBox]] = None,
    ) -> List[ZebraCrossingViolationEvent]:
        """Evaluate tracked vehicles against the calibrated zebra-crossing polygon."""
        events: List[ZebraCrossingViolationEvent] = []
        pedestrians_in_crosswalk = self._count_pedestrians_in_region(pedestrian_boxes)
        pedestrian_present = pedestrians_in_crosswalk > 0

        sig_state = signal_obs.state if signal_obs else SignalState.UNKNOWN
        sig_verified = signal_obs.verified if signal_obs else False

        # If rule enforces only during RED and signal is verified GREEN, skip intrusion
        if (
            self.config.require_red_signal
            and sig_verified
            and sig_state == SignalState.GREEN
            and not pedestrian_present
        ):
            return events

        for trk in tracks:
            if trk.tracking_id in self._triggered_tracks:
                continue

            inside = point_in_polygon(
                trk.bbox.bottom_center, self.config.polygon_points
            )
            if not inside:
                self._dwell_counts.pop(trk.tracking_id, None)
                continue

            dwell = self._dwell_counts.get(trk.tracking_id, 0) + 1
            self._dwell_counts[trk.tracking_id] = dwell

            if dwell < self.config.min_dwell_frames:
                continue

            self._triggered_tracks.add(trk.tracking_id)

            # Flag for manual review if signal is required but unverified/unknown
            needs_review = (
                self.config.require_red_signal
                and (not sig_verified or sig_state != SignalState.RED)
                and not pedestrian_present
            )
            reason = (
                "zebra_intrusion_with_pedestrian"
                if pedestrian_present
                else (
                    "zebra_obstruction_on_red"
                    if sig_verified and sig_state == SignalState.RED
                    else "zebra_intrusion_unverified_signal"
                )
            )
            events.append(
                ZebraCrossingViolationEvent(
                    camera_id=self.camera_id,
                    tracking_id=trk.tracking_id,
                    region_name=self.config.name,
                    detected_at=timestamp_utc,
                    vehicle_bbox=trk.bbox,
                    plate_text=trk.plate_text,
                    signal_state=sig_state,
                    dwell_frames=dwell,
                    pedestrian_present=pedestrian_present,
                    confidence=round(trk.confidence, 4),
                    requires_manual_review=needs_review,
                    reason=reason,
                )
            )

        return events
