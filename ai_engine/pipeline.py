"""Unified AI traffic analytics pipeline orchestrating Phases 2–5 modules."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from ai_engine.camera.base import FramePacket
from ai_engine.evidence.packager import (
    EvidencePackageRequest,
    EvidencePackageResult,
    EvidencePackager,
)
from ai_engine.helmet_detection.detector import (
    HelmetComplianceAnalyzer,
    HelmetReviewDecision,
)
from ai_engine.number_plate.anpr_pipeline import ANPRPipeline
from ai_engine.seatbelt_detection.detector import (
    SeatbeltComplianceAnalyzer,
    SeatbeltReviewDecision,
)
from ai_engine.tracking.bytetrack_tracker import BaseVehicleTracker, TrackedVehicle
from ai_engine.traffic_signal.red_light_analyzer import RedLightViolationAnalyzer
from ai_engine.traffic_signal.signal_detector import (
    BaseSignalStateProvider,
    SignalObservation,
    SignalState,
)
from ai_engine.traffic_signal.zebra_crossing_analyzer import ZebraCrossingAnalyzer
from ai_engine.vehicle_detection.base import BaseVehicleDetector


@dataclass
class DetectedViolationRecord:
    """Normalized violation event emitted by the AI pipeline for backend ingestion."""

    camera_id: str
    tracking_id: str
    violation_type: str
    detected_at: datetime
    confidence: float
    review_status: str  # pending, manual_verification_required
    plate_text: Optional[str]
    signal_state: Optional[str]
    evidence: EvidencePackageResult
    metadata: dict = field(default_factory=dict)


@dataclass
class FrameAnalysisOutput:
    """All tracks and violations extracted from a single processed frame."""

    tracks: List[TrackedVehicle]
    violations: List[DetectedViolationRecord]


class SmartTrafficPipeline:
    """Composes independent AI modules into a per-camera frame processing pipeline."""

    def __init__(
        self,
        *,
        camera_id: str,
        vehicle_detector: BaseVehicleDetector,
        tracker: BaseVehicleTracker,
        evidence_packager: EvidencePackager,
        anpr_pipeline: Optional[ANPRPipeline] = None,
        helmet_analyzer: Optional[HelmetComplianceAnalyzer] = None,
        seatbelt_analyzer: Optional[SeatbeltComplianceAnalyzer] = None,
        signal_provider: Optional[BaseSignalStateProvider] = None,
        red_light_analyzer: Optional[RedLightViolationAnalyzer] = None,
        zebra_analyzer: Optional[ZebraCrossingAnalyzer] = None,
    ) -> None:
        self.camera_id = camera_id
        self.vehicle_detector = vehicle_detector
        self.tracker = tracker
        self.evidence_packager = evidence_packager
        self.anpr_pipeline = anpr_pipeline
        self.helmet_analyzer = helmet_analyzer
        self.seatbelt_analyzer = seatbelt_analyzer
        self.signal_provider = signal_provider
        self.red_light_analyzer = red_light_analyzer
        self.zebra_analyzer = zebra_analyzer
        self._violation_seq = 0
        self._checked_compliance_tracks: set[str] = set()

    def _next_ref(self, ts: datetime) -> str:
        self._violation_seq += 1
        return f"JPR-{ts.strftime('%Y%m%d%H%M%S')}-{self._violation_seq:04d}"

    def process_frame(
        self,
        packet: FramePacket,
        buffered_frames: List[FramePacket],
    ) -> FrameAnalysisOutput:
        """Run detection, tracking, ANPR, compliance checks, and signal violation rules."""
        detections = self.vehicle_detector.detect(
            packet.frame, detected_at=packet.timestamp_utc
        )
        tracks = self.tracker.update(detections, packet.timestamp_utc)
        violations: List[DetectedViolationRecord] = []

        # Run ANPR on newly tracked or low-confidence-plate vehicles
        plate_crops: dict[str, object] = {}
        if self.anpr_pipeline is not None:
            for trk in tracks:
                if trk.plate_confidence < 0.85:
                    anpr_res = self.anpr_pipeline.recognize_vehicle_plate(
                        packet.frame, trk.bbox
                    )
                    if anpr_res.normalized_plate:
                        self.tracker.attach_plate(
                            trk.tracking_id,
                            anpr_res.normalized_plate,
                            anpr_res.ocr_confidence,
                        )
                    if anpr_res.original_plate_crop is not None:
                        plate_crops[trk.tracking_id] = anpr_res.original_plate_crop

        # Signal observation (synchronized to current frame timestamp)
        signal_obs: Optional[SignalObservation] = None
        if self.signal_provider is not None:
            signal_obs = self.signal_provider.get_signal_state(
                packet.frame, timestamp_utc=packet.timestamp_utc
            )

        # Compliance checks (helmet / seatbelt) evaluated once per tracked pass
        for trk in tracks:
            if trk.tracking_id in self._checked_compliance_tracks:
                continue
            self._checked_compliance_tracks.add(trk.tracking_id)

            if self.helmet_analyzer is not None:
                h_res = self.helmet_analyzer.assess_vehicle(
                    frame=packet.frame,
                    tracking_id=trk.tracking_id,
                    vehicle_class=trk.vehicle_class,
                    vehicle_bbox=trk.bbox,
                )
                if h_res.decision in (
                    HelmetReviewDecision.VIOLATION_CONFIRMED,
                    HelmetReviewDecision.UNCERTAIN_NEEDS_REVIEW,
                ):
                    ref = self._next_ref(packet.timestamp_utc)
                    ev = self.evidence_packager.create_package(
                        EvidencePackageRequest(
                            violation_ref=ref,
                            camera_id=self.camera_id,
                            violation_type="no_helmet",
                            detected_at=packet.timestamp_utc,
                            confidence=h_res.max_violation_confidence or trk.confidence,
                            ai_model_version=h_res.model_version,
                            tracking_id=trk.tracking_id,
                            original_frame=packet.frame,
                            vehicle_bbox=trk.bbox,
                            plate_crop=plate_crops.get(trk.tracking_id),
                            buffered_frames=buffered_frames,
                            plate_text=trk.plate_text,
                        )
                    )
                    violations.append(
                        DetectedViolationRecord(
                            camera_id=self.camera_id,
                            tracking_id=trk.tracking_id,
                            violation_type="no_helmet",
                            detected_at=packet.timestamp_utc,
                            confidence=h_res.max_violation_confidence or trk.confidence,
                            review_status=(
                                "manual_verification_required"
                                if h_res.requires_manual_review
                                else "pending"
                            ),
                            plate_text=trk.plate_text,
                            signal_state=None,
                            evidence=ev,
                            metadata={"reason": h_res.reason, "rider_count": h_res.rider_count},
                        )
                    )

            if self.seatbelt_analyzer is not None:
                s_res = self.seatbelt_analyzer.assess_vehicle(
                    frame=packet.frame,
                    tracking_id=trk.tracking_id,
                    vehicle_class=trk.vehicle_class,
                    vehicle_bbox=trk.bbox,
                )
                if s_res.decision in (
                    SeatbeltReviewDecision.VIOLATION_CONFIRMED,
                    SeatbeltReviewDecision.UNCERTAIN_NEEDS_REVIEW,
                ):
                    ref = self._next_ref(packet.timestamp_utc)
                    ev = self.evidence_packager.create_package(
                        EvidencePackageRequest(
                            violation_ref=ref,
                            camera_id=self.camera_id,
                            violation_type="no_seatbelt",
                            detected_at=packet.timestamp_utc,
                            confidence=s_res.confidence or trk.confidence,
                            ai_model_version=s_res.model_version,
                            tracking_id=trk.tracking_id,
                            original_frame=packet.frame,
                            vehicle_bbox=trk.bbox,
                            plate_crop=plate_crops.get(trk.tracking_id),
                            buffered_frames=buffered_frames,
                            plate_text=trk.plate_text,
                        )
                    )
                    violations.append(
                        DetectedViolationRecord(
                            camera_id=self.camera_id,
                            tracking_id=trk.tracking_id,
                            violation_type="no_seatbelt",
                            detected_at=packet.timestamp_utc,
                            confidence=s_res.confidence or trk.confidence,
                            review_status=(
                                "manual_verification_required"
                                if s_res.requires_manual_review
                                else "pending"
                            ),
                            plate_text=trk.plate_text,
                            signal_state=None,
                            evidence=ev,
                            metadata={"reason": s_res.reason},
                        )
                    )

        # Red-light stop-line violations (verified signal + pre/post evidence)
        if self.red_light_analyzer is not None:
            active_signal = signal_obs or SignalObservation(
                state=SignalState.UNKNOWN,
                confidence=0.0,
                verified=False,
                source="unknown",
                observed_at=packet.timestamp_utc,
            )
            completed_rl = self.red_light_analyzer.process_frame(
                current_packet=packet,
                tracks=tracks,
                signal_obs=active_signal,
                buffered_frames=buffered_frames,
            )
            for cap in completed_rl:
                ref = self._next_ref(cap.crossing_timestamp)
                combined_frames = cap.pre_event_frames + cap.post_event_frames
                ev = self.evidence_packager.create_package(
                    EvidencePackageRequest(
                        violation_ref=ref,
                        camera_id=self.camera_id,
                        violation_type="red_light",
                        detected_at=cap.crossing_timestamp,
                        confidence=cap.signal_confidence,
                        ai_model_version=self.vehicle_detector.model_version,
                        tracking_id=cap.tracking_id,
                        original_frame=(
                            cap.pre_event_frames[-1].frame
                            if cap.pre_event_frames
                            else packet.frame
                        ),
                        vehicle_bbox=cap.vehicle_bbox,
                        buffered_frames=combined_frames,
                        plate_text=cap.plate_text,
                    )
                )
                violations.append(
                    DetectedViolationRecord(
                        camera_id=self.camera_id,
                        tracking_id=cap.tracking_id,
                        violation_type="red_light",
                        detected_at=cap.crossing_timestamp,
                        confidence=cap.signal_confidence,
                        review_status="pending",
                        plate_text=cap.plate_text,
                        signal_state=cap.signal_state.value,
                        evidence=ev,
                        metadata={"stop_line": cap.stop_line_name},
                    )
                )

        # Zebra-crossing intrusion violations
        if self.zebra_analyzer is not None:
            zebra_events = self.zebra_analyzer.evaluate_tracks(
                tracks=tracks,
                timestamp_utc=packet.timestamp_utc,
                signal_obs=signal_obs,
            )
            for zev in zebra_events:
                ref = self._next_ref(zev.detected_at)
                ev = self.evidence_packager.create_package(
                    EvidencePackageRequest(
                        violation_ref=ref,
                        camera_id=self.camera_id,
                        violation_type="zebra_crossing",
                        detected_at=zev.detected_at,
                        confidence=zev.confidence,
                        ai_model_version=self.vehicle_detector.model_version,
                        tracking_id=zev.tracking_id,
                        original_frame=packet.frame,
                        vehicle_bbox=zev.vehicle_bbox,
                        buffered_frames=buffered_frames,
                        plate_text=zev.plate_text,
                    )
                )
                violations.append(
                    DetectedViolationRecord(
                        camera_id=self.camera_id,
                        tracking_id=zev.tracking_id,
                        violation_type="zebra_crossing",
                        detected_at=zev.detected_at,
                        confidence=zev.confidence,
                        review_status=(
                            "manual_verification_required"
                            if zev.requires_manual_review
                            else "pending"
                        ),
                        plate_text=zev.plate_text,
                        signal_state=zev.signal_state.value,
                        evidence=ev,
                        metadata={
                            "region": zev.region_name,
                            "dwell_frames": zev.dwell_frames,
                            "pedestrian_present": zev.pedestrian_present,
                            "reason": zev.reason,
                        },
                    )
                )

        return FrameAnalysisOutput(tracks=tracks, violations=violations)
