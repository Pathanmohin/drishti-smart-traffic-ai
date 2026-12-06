"""ByteTrack-style two-stage multi-object vehicle tracker with trajectory history."""

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Deque, Dict, List, Optional, Tuple

import numpy as np

from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.vehicle_detection.base import VehicleDetection


@dataclass(frozen=True)
class TrackPoint:
    """Ground-proxy trajectory sample for stop-line and zebra-crossing analysis."""

    x: float
    y: float
    timestamp_utc: datetime


@dataclass
class TrackedVehicle:
    """Tracked vehicle state maintained across frames."""

    tracking_id: str
    vehicle_class: VehicleClass
    confidence: float
    bbox: BoundingBox
    first_seen_at: datetime
    last_seen_at: datetime
    hits: int = 1
    age_since_update: int = 0
    velocity: Tuple[float, float] = (0.0, 0.0)
    is_new: bool = True
    plate_text: Optional[str] = None
    plate_confidence: float = 0.0
    trail: Deque[TrackPoint] = field(default_factory=lambda: deque(maxlen=60))


class BaseVehicleTracker(ABC):
    """Abstract interface for multi-object vehicle trackers."""

    @abstractmethod
    def update(
        self,
        detections: List[VehicleDetection],
        timestamp_utc: datetime,
    ) -> List[TrackedVehicle]:
        """Update tracker state with current-frame detections and return active tracks."""

    @abstractmethod
    def attach_plate(
        self,
        tracking_id: str,
        plate_text: str,
        confidence: float,
    ) -> None:
        """Associate an OCR registration plate with a tracked vehicle."""


def _linear_assignment(iou_matrix: np.ndarray, iou_threshold: float) -> Tuple[List[Tuple[int, int]], List[int], List[int]]:
    """Match rows (tracks) to cols (detections) above IoU threshold."""
    num_tracks, num_dets = iou_matrix.shape
    if num_tracks == 0 or num_dets == 0:
        return [], list(range(num_tracks)), list(range(num_dets))

    matched: List[Tuple[int, int]] = []
    unmatched_tracks = set(range(num_tracks))
    unmatched_dets = set(range(num_dets))

    try:
        from scipy.optimize import linear_sum_assignment

        row_ind, col_ind = linear_sum_assignment(-iou_matrix)
        for r, c in zip(row_ind.tolist(), col_ind.tolist()):
            if iou_matrix[r, c] >= iou_threshold:
                matched.append((r, c))
                unmatched_tracks.discard(r)
                unmatched_dets.discard(c)
    except ImportError:
        # Pure-NumPy greedy fallback sorted by descending IoU
        pairs = [
            (float(iou_matrix[r, c]), r, c)
            for r in range(num_tracks)
            for c in range(num_dets)
            if iou_matrix[r, c] >= iou_threshold
        ]
        pairs.sort(reverse=True)
        for _, r, c in pairs:
            if r in unmatched_tracks and c in unmatched_dets:
                matched.append((r, c))
                unmatched_tracks.discard(r)
                unmatched_dets.discard(c)

    return matched, sorted(unmatched_tracks), sorted(unmatched_dets)


def _predict_bbox(track: TrackedVehicle) -> BoundingBox:
    """Predict next-frame box using smoothed center velocity."""
    vx, vy = track.velocity
    return BoundingBox(
        x1=track.bbox.x1 + vx,
        y1=track.bbox.y1 + vy,
        x2=track.bbox.x2 + vx,
        y2=track.bbox.y2 + vy,
    )


class ByteTrackVehicleTracker(BaseVehicleTracker):
    """
    Two-stage ByteTrack association:
      1. Associate high-confidence detections (>= high_thresh) to predicted tracks.
      2. Associate low-confidence detections (>= low_thresh) to leftover tracks
         to survive partial occlusions without spawning duplicate IDs.
    """

    def __init__(
        self,
        high_thresh: float = 0.50,
        low_thresh: float = 0.20,
        iou_threshold: float = 0.25,
        max_age: int = 15,
        min_hits: int = 2,
        camera_prefix: str = "TRK",
    ) -> None:
        self.high_thresh = high_thresh
        self.low_thresh = low_thresh
        self.iou_threshold = iou_threshold
        self.max_age = max_age
        self.min_hits = min_hits
        self.camera_prefix = camera_prefix

        self._next_seq = 1
        self._tracks: Dict[str, TrackedVehicle] = {}
        self._emitted_new_ids: set[str] = set()

    def _compute_iou_matrix(
        self, track_list: List[TrackedVehicle], det_list: List[VehicleDetection]
    ) -> np.ndarray:
        matrix = np.zeros((len(track_list), len(det_list)), dtype=np.float32)
        for r, trk in enumerate(track_list):
            pred_box = _predict_bbox(trk)
            for c, det in enumerate(det_list):
                matrix[r, c] = pred_box.iou(det.bbox)
        return matrix

    def _apply_match(
        self,
        track: TrackedVehicle,
        det: VehicleDetection,
        timestamp_utc: datetime,
    ) -> None:
        old_cx, old_cy = track.bbox.center
        new_cx, new_cy = det.bbox.center
        dx, dy = new_cx - old_cx, new_cy - old_cy
        # Exponential moving average for stable velocity estimation
        vx = 0.6 * track.velocity[0] + 0.4 * dx
        vy = 0.6 * track.velocity[1] + 0.4 * dy

        track.bbox = det.bbox
        track.confidence = det.confidence
        track.vehicle_class = det.vehicle_class
        track.last_seen_at = timestamp_utc
        track.hits += 1
        track.age_since_update = 0
        track.velocity = (vx, vy)
        bx, by = det.bbox.bottom_center
        track.trail.append(TrackPoint(x=bx, y=by, timestamp_utc=timestamp_utc))

    def update(
        self,
        detections: List[VehicleDetection],
        timestamp_utc: datetime,
    ) -> List[TrackedVehicle]:
        """Run two-stage association and return confirmed active tracks."""
        high_dets = [d for d in detections if d.confidence >= self.high_thresh]
        low_dets = [
            d for d in detections if self.low_thresh <= d.confidence < self.high_thresh
        ]

        active_tracks = list(self._tracks.values())
        iou_high = self._compute_iou_matrix(active_tracks, high_dets)
        matched_high, unm_trk_idx, unm_high_det_idx = _linear_assignment(
            iou_high, self.iou_threshold
        )

        for r, c in matched_high:
            self._apply_match(active_tracks[r], high_dets[c], timestamp_utc)

        # Stage 2: associate remaining tracks with lower-confidence detections
        leftover_tracks = [active_tracks[i] for i in unm_trk_idx]
        iou_low = self._compute_iou_matrix(leftover_tracks, low_dets)
        matched_low, still_unm_rel_idx, _ = _linear_assignment(
            iou_low, self.iou_threshold
        )

        for r, c in matched_low:
            self._apply_match(leftover_tracks[r], low_dets[c], timestamp_utc)

        # Age unmatched tracks and prune expired ones
        for rel_idx in still_unm_rel_idx:
            trk = leftover_tracks[rel_idx]
            trk.age_since_update += 1
            if trk.age_since_update > self.max_age:
                self._tracks.pop(trk.tracking_id, None)

        # Spawn new tracks only from unmatched high-confidence detections
        for det_idx in unm_high_det_idx:
            det = high_dets[det_idx]
            tid = f"{self.camera_prefix}-{self._next_seq:06d}"
            self._next_seq += 1
            bx, by = det.bbox.bottom_center
            trail: Deque[TrackPoint] = deque(maxlen=60)
            trail.append(TrackPoint(x=bx, y=by, timestamp_utc=timestamp_utc))
            self._tracks[tid] = TrackedVehicle(
                tracking_id=tid,
                vehicle_class=det.vehicle_class,
                confidence=det.confidence,
                bbox=det.bbox,
                first_seen_at=timestamp_utc,
                last_seen_at=timestamp_utc,
                hits=1,
                age_since_update=0,
                is_new=True,
                trail=trail,
            )

        # Emit confirmed tracks updated on this frame, marking is_new once only
        confirmed: List[TrackedVehicle] = []
        for trk in self._tracks.values():
            if trk.age_since_update == 0 and trk.hits >= self.min_hits:
                if trk.tracking_id in self._emitted_new_ids:
                    trk.is_new = False
                else:
                    trk.is_new = True
                    self._emitted_new_ids.add(trk.tracking_id)
                confirmed.append(trk)

        return confirmed

    def attach_plate(
        self,
        tracking_id: str,
        plate_text: str,
        confidence: float,
    ) -> None:
        """Keep the highest-confidence OCR reading attached to this vehicle track."""
        trk = self._tracks.get(tracking_id)
        if trk is None:
            return
        if confidence >= trk.plate_confidence:
            trk.plate_text = plate_text
            trk.plate_confidence = confidence
