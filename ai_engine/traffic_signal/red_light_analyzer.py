"""Red-light violation analyzer requiring verified signal state, stop-line geometry, and pre/post evidence."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Set

from ai_engine.camera.base import FramePacket
from ai_engine.core.geometry import BoundingBox
from ai_engine.tracking.bytetrack_tracker import TrackedVehicle
from ai_engine.traffic_signal.geometry_rules import (
    Point2D,
    crossed_stop_line_in_direction,
)
from ai_engine.traffic_signal.signal_detector import SignalObservation, SignalState


@dataclass(frozen=True)
class StopLineConfig:
    """Calibrated stop-line segment in pixel coordinates."""

    name: str
    start_point: Point2D
    end_point: Point2D
    approach_side: str = "negative"
    prohibited_phases: tuple[SignalState, ...] = (SignalState.RED,)


@dataclass
class PendingRedLightCapture:
    """Tracks post-event frame collection after a prohibited stop-line crossing."""

    camera_id: str
    tracking_id: str
    stop_line_name: str
    signal_state: SignalState
    signal_confidence: float
    crossing_timestamp: datetime
    vehicle_bbox: BoundingBox
    plate_text: Optional[str]
    pre_event_frames: List[FramePacket]
    post_event_frames: List[FramePacket] = field(default_factory=list)
    post_frames_target: int = 5
    completed: bool = False


class RedLightViolationAnalyzer:
    """
    Evaluates stop-line crossings against verified traffic signal states.

    Safety rule: NEVER infers a red-light violation from stop-line crossing alone.
    Requires verified signal phase, synchronized timestamps, and directed crossing.
    """

    def __init__(
        self,
        camera_id: str,
        stop_line: StopLineConfig,
        *,
        max_timestamp_skew_seconds: float = 1.5,
        post_event_frames: int = 5,
    ) -> None:
        self.camera_id = camera_id
        self.stop_line = stop_line
        self.max_timestamp_skew_seconds = max_timestamp_skew_seconds
        self.post_event_frames = post_event_frames
        self._triggered_tracks: Set[str] = set()
        self._pending_captures: Dict[str, PendingRedLightCapture] = {}

    def process_frame(
        self,
        *,
        current_packet: FramePacket,
        tracks: List[TrackedVehicle],
        signal_obs: SignalObservation,
        buffered_frames: List[FramePacket],
    ) -> List[PendingRedLightCapture]:
        """
        Check tracks for prohibited stop-line crossings and collect post-event frames.
        Returns newly completed captures ready for evidence packaging.
        """
        # 1. Advance any existing post-event captures
        completed_now: List[PendingRedLightCapture] = []
        for tid in list(self._pending_captures.keys()):
            cap = self._pending_captures[tid]
            cap.post_event_frames.append(current_packet)
            if len(cap.post_event_frames) >= cap.post_frames_target:
                cap.completed = True
                completed_now.append(cap)
                self._pending_captures.pop(tid, None)

        # 2. Never infer violation without a verified, time-synchronized prohibited signal
        if not signal_obs.verified:
            return completed_now
        if signal_obs.state not in self.stop_line.prohibited_phases:
            return completed_now

        skew = abs(
            (current_packet.timestamp_utc - signal_obs.observed_at).total_seconds()
        )
        if skew > self.max_timestamp_skew_seconds:
            return completed_now

        # 3. Check directed stop-line crossing for tracked vehicles
        for trk in tracks:
            if trk.tracking_id in self._triggered_tracks:
                continue
            if len(trk.trail) < 2:
                continue

            p_prev = (trk.trail[-2].x, trk.trail[-2].y)
            p_curr = (trk.trail[-1].x, trk.trail[-1].y)

            crossed = crossed_stop_line_in_direction(
                p_prev,
                p_curr,
                self.stop_line.start_point,
                self.stop_line.end_point,
                approach_side=self.stop_line.approach_side,
            )
            if not crossed:
                continue

            self._triggered_tracks.add(trk.tracking_id)
            capture = PendingRedLightCapture(
                camera_id=self.camera_id,
                tracking_id=trk.tracking_id,
                stop_line_name=self.stop_line.name,
                signal_state=signal_obs.state,
                signal_confidence=signal_obs.confidence,
                crossing_timestamp=current_packet.timestamp_utc,
                vehicle_bbox=trk.bbox,
                plate_text=trk.plate_text,
                pre_event_frames=list(buffered_frames),
                post_frames_target=self.post_event_frames,
            )
            if self.post_event_frames <= 0:
                capture.completed = True
                completed_now.append(capture)
            else:
                self._pending_captures[trk.tracking_id] = capture

        return completed_now
