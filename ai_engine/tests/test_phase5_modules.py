"""Unit tests for Phase 5 modules: Signal Detection, Red-Light, Zebra-Crossing & Pipeline."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

import cv2
import numpy as np

from ai_engine.camera.base import FramePacket
from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.evidence.packager import EvidencePackager
from ai_engine.tracking.bytetrack_tracker import ByteTrackVehicleTracker, TrackPoint, TrackedVehicle
from ai_engine.traffic_signal.geometry_rules import (
    crossed_stop_line_in_direction,
    point_in_polygon,
)
from ai_engine.traffic_signal.red_light_analyzer import (
    RedLightViolationAnalyzer,
    StopLineConfig,
)
from ai_engine.traffic_signal.signal_detector import (
    HSVSignalLampDetector,
    SignalObservation,
    SignalState,
)
from ai_engine.traffic_signal.zebra_crossing_analyzer import (
    ZebraCrossingAnalyzer,
    ZebraCrossingConfig,
)
from ai_engine.vehicle_detection.base import BaseVehicleDetector, VehicleDetection
from ai_engine.pipeline import SmartTrafficPipeline


def _make_signal_frame(color: str) -> np.ndarray:
    """Create synthetic frame with a bright RED or GREEN traffic signal inside ROI (20,20,60,120)."""
    frame = np.zeros((300, 400, 3), dtype=np.uint8)
    if color == "RED":
        cv2.circle(frame, (40, 40), 12, (0, 0, 255), -1)  # BGR Red
    elif color == "GREEN":
        cv2.circle(frame, (40, 100), 12, (0, 230, 0), -1)  # BGR Green
    return frame


def test_hsv_signal_detector_requires_consensus() -> None:
    """Signal detector must reach temporal consensus before returning verified=True."""
    detector = HSVSignalLampDetector(
        signal_roi=BoundingBox(20, 20, 60, 120),
        consensus_frames=2,
    )
    red_frame = _make_signal_frame("RED")
    t0 = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)

    obs1 = detector.get_signal_state(red_frame, t0)
    assert obs1.state == SignalState.RED
    assert obs1.verified is False  # First frame alone is not yet verified

    obs2 = detector.get_signal_state(red_frame, t0 + timedelta(milliseconds=200))
    assert obs2.state == SignalState.RED
    assert obs2.verified is True

    blank = np.zeros((300, 400, 3), dtype=np.uint8)
    obs3 = detector.get_signal_state(blank, t0 + timedelta(milliseconds=400))
    assert obs3.state == SignalState.UNKNOWN
    assert obs3.verified is False


def test_stop_line_directed_crossing_geometry() -> None:
    """Crossing detection must enforce movement direction across the stop-line."""
    # Horizontal line from left (100, 200) to right (300, 200)
    # Moving downward y: 180 -> 220 crosses from negative side to positive side
    assert crossed_stop_line_in_direction(
        (200, 180),
        (200, 220),
        (100, 200),
        (300, 200),
        approach_side="negative",
    ) is True

    # Moving opposite direction y: 220 -> 180 should NOT trigger approach_side='negative'
    assert crossed_stop_line_in_direction(
        (200, 220),
        (200, 180),
        (100, 200),
        (300, 200),
        approach_side="negative",
    ) is False


def test_red_light_requires_verified_signal_and_captures_pre_post_frames() -> None:
    """Red-light violations must NEVER fire on GREEN/UNKNOWN, and must capture pre+post clips."""
    analyzer = RedLightViolationAnalyzer(
        camera_id="JPR-CAM-001",
        stop_line=StopLineConfig(
            name="MI Road Stop Line",
            start_point=(50, 200),
            end_point=(350, 200),
            approach_side="negative",
        ),
        post_event_frames=2,
    )
    t0 = datetime(2026, 12, 4, 11, 0, 0, tzinfo=timezone.utc)
    frame = _make_signal_frame("RED")

    pkt0 = FramePacket("JPR-CAM-001", 1, t0, frame, 400, 300, 5.0)
    pkt1 = FramePacket("JPR-CAM-001", 2, t0 + timedelta(milliseconds=200), frame, 400, 300, 5.0)
    pkt2 = FramePacket("JPR-CAM-001", 3, t0 + timedelta(milliseconds=400), frame, 400, 300, 5.0)
    pkt3 = FramePacket("JPR-CAM-001", 4, t0 + timedelta(milliseconds=600), frame, 400, 300, 5.0)

    trk = TrackedVehicle(
        tracking_id="JPR01-000099",
        vehicle_class=VehicleClass.CAR,
        confidence=0.92,
        bbox=BoundingBox(160, 150, 240, 220),
        first_seen_at=t0,
        last_seen_at=t0,
        plate_text="RJ14CA1234",
    )
    trk.trail.append(TrackPoint(200, 180, t0))
    trk.trail.append(TrackPoint(200, 220, t0 + timedelta(milliseconds=200)))

    # Unverified signal -> MUST NOT trigger violation
    unverified_obs = SignalObservation(
        SignalState.RED, 0.9, False, "vision_roi", pkt1.timestamp_utc
    )
    assert (
        analyzer.process_frame(
            current_packet=pkt1,
            tracks=[trk],
            signal_obs=unverified_obs,
            buffered_frames=[pkt0, pkt1],
        )
        == []
    )

    # Verified RED signal -> starts capture, completes after 2 post-event frames
    verified_red = SignalObservation(
        SignalState.RED, 0.95, True, "vision_roi", pkt1.timestamp_utc
    )
    assert (
        analyzer.process_frame(
            current_packet=pkt1,
            tracks=[trk],
            signal_obs=verified_red,
            buffered_frames=[pkt0, pkt1],
        )
        == []
    )
    # 1st post-event frame
    assert (
        analyzer.process_frame(
            current_packet=pkt2,
            tracks=[trk],
            signal_obs=verified_red,
            buffered_frames=[pkt0, pkt1, pkt2],
        )
        == []
    )
    # 2nd post-event frame completes capture
    completed = analyzer.process_frame(
        current_packet=pkt3,
        tracks=[trk],
        signal_obs=verified_red,
        buffered_frames=[pkt0, pkt1, pkt2, pkt3],
    )
    assert len(completed) == 1
    assert completed[0].tracking_id == "JPR01-000099"
    assert len(completed[0].pre_event_frames) == 2
    assert len(completed[0].post_event_frames) == 2


def test_zebra_crossing_dwell_and_pedestrian_flag() -> None:
    """Zebra crossing analyzer should track dwell frames and pedestrian presence."""
    poly = [(100.0, 180.0), (300.0, 180.0), (300.0, 260.0), (100.0, 260.0)]
    assert point_in_polygon((200.0, 220.0), poly) is True

    zebra = ZebraCrossingAnalyzer(
        camera_id="JPR-CAM-001",
        config=ZebraCrossingConfig(
            name="Zebra East",
            polygon_points=poly,
            min_dwell_frames=2,
            require_red_signal=True,
        ),
    )
    t0 = datetime(2026, 12, 4, 11, 5, 0, tzinfo=timezone.utc)
    trk = TrackedVehicle(
        tracking_id="JPR01-000105",
        vehicle_class=VehicleClass.CAR,
        confidence=0.89,
        bbox=BoundingBox(150, 160, 230, 230),  # bottom_center (190, 230) inside poly
        first_seen_at=t0,
        last_seen_at=t0,
    )
    red_obs = SignalObservation(SignalState.RED, 0.96, True, "vision_roi", t0)
    ped = BoundingBox(240, 170, 270, 240)  # bottom_center (255, 240) inside poly

    assert zebra.evaluate_tracks(tracks=[trk], timestamp_utc=t0, signal_obs=red_obs, pedestrian_boxes=[ped]) == []
    events = zebra.evaluate_tracks(tracks=[trk], timestamp_utc=t0 + timedelta(seconds=1), signal_obs=red_obs, pedestrian_boxes=[ped])
    assert len(events) == 1
    assert events[0].pedestrian_present is True
    assert events[0].requires_manual_review is False


class _ScriptedDetector(BaseVehicleDetector):
    def __init__(self, script: List[List[VehicleDetection]]) -> None:
        self._script = script
        self._idx = 0

    @property
    def model_version(self) -> str:
        return "scripted-detector-v1"

    def detect(
        self, frame: np.ndarray, detected_at: Optional[datetime] = None
    ) -> List[VehicleDetection]:
        out = self._script[self._idx] if self._idx < len(self._script) else []
        self._idx += 1
        return out


def test_unified_pipeline_emits_red_light_evidence(tmp_path: Path) -> None:
    """End-to-end pipeline should link detector -> tracker -> signal -> red-light -> evidence."""
    t0 = datetime(2026, 12, 4, 12, 0, 0, tzinfo=timezone.utc)
    red_frame = _make_signal_frame("RED")

    det_script = [
        [VehicleDetection(VehicleClass.CAR, "car", 0.92, BoundingBox(160, 120, 240, 190), t0)],
        [VehicleDetection(VehicleClass.CAR, "car", 0.92, BoundingBox(160, 145, 240, 215), t0 + timedelta(milliseconds=200))],
        [VehicleDetection(VehicleClass.CAR, "car", 0.92, BoundingBox(160, 165, 240, 235), t0 + timedelta(milliseconds=400))],
    ]

    pipeline = SmartTrafficPipeline(
        camera_id="JPR-CAM-001",
        vehicle_detector=_ScriptedDetector(det_script),
        tracker=ByteTrackVehicleTracker(min_hits=2, camera_prefix="JPR01"),
        evidence_packager=EvidencePackager(tmp_path / "evidence", save_video_clips=True),
        signal_provider=HSVSignalLampDetector(BoundingBox(20, 20, 60, 120), consensus_frames=2),
        red_light_analyzer=RedLightViolationAnalyzer(
            camera_id="JPR-CAM-001",
            stop_line=StopLineConfig("StopLine-1", (50, 200), (350, 200)),
            post_event_frames=1,
        ),
    )

    buf: List[FramePacket] = []
    all_violations = []
    for i in range(3):
        pkt = FramePacket(
            "JPR-CAM-001",
            i + 1,
            t0 + timedelta(milliseconds=200 * i),
            red_frame,
            400,
            300,
            5.0,
        )
        buf.append(pkt)
        out = pipeline.process_frame(pkt, buf)
        all_violations.extend(out.violations)

    assert len(all_violations) == 1
    v = all_violations[0]
    assert v.violation_type == "red_light"
    assert v.signal_state == "RED"
    assert (tmp_path / "evidence" / v.evidence.original_image_path).exists()
    assert v.evidence.video_clip_path is not None
