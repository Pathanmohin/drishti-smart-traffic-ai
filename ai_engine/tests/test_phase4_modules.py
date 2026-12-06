"""Unit tests for Phase 4 modules: Helmet, Seat Belt, and Tamper-Evident Evidence."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

import cv2
import numpy as np

from ai_engine.camera.base import FramePacket
from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.evidence.packager import (
    EvidencePackageRequest,
    EvidencePackager,
    enforce_storage_retention,
    verify_evidence_integrity,
)
from ai_engine.helmet_detection.detector import (
    BaseHelmetDetector,
    HelmetComplianceAnalyzer,
    HelmetReviewDecision,
    HelmetStatus,
)
from ai_engine.seatbelt_detection.detector import (
    BaseSeatbeltDetector,
    SeatbeltComplianceAnalyzer,
    SeatbeltReviewDecision,
    SeatbeltStatus,
)


def _sharp_synthetic_frame(width: int = 640, height: int = 480) -> np.ndarray:
    """Create a mid-brightness frame with crisp high-frequency edges for Laplacian sharpness."""
    frame = np.full((height, width, 3), 128, dtype=np.uint8)
    for x in range(20, width, 24):
        cv2.line(frame, (x, 20), (x, height - 20), (30, 30, 30), 2)
    for y in range(20, height, 24):
        cv2.line(frame, (20, y), (width - 20, y), (220, 220, 220), 2)
    return frame


class _StubHelmetDetector(BaseHelmetDetector):
    def __init__(self, outputs: List[tuple[HelmetStatus, float, BoundingBox]]) -> None:
        self._outputs = outputs

    @property
    def model_version(self) -> str:
        return "stub-helmet-v1"

    def detect_riders(
        self, rider_region_bgr: np.ndarray
    ) -> List[tuple[HelmetStatus, float, BoundingBox]]:
        return self._outputs


class _StubSeatbeltDetector(BaseSeatbeltDetector):
    def __init__(self, status: SeatbeltStatus, conf: float) -> None:
        self._status = status
        self._conf = conf

    @property
    def model_version(self) -> str:
        return "stub-seatbelt-v1"

    def predict_seatbelt(self, cabin_crop_bgr: np.ndarray) -> tuple[SeatbeltStatus, float]:
        return self._status, self._conf


def test_helmet_multi_rider_and_quality_gating() -> None:
    """Helmet analyzer should flag multi-rider violations and gate blurry/low-conf images."""
    sharp = _sharp_synthetic_frame()
    bike_box = BoundingBox(200, 180, 340, 380)

    # Multi-rider: rider 1 wears helmet, pillion does not -> confirmed violation
    multi_analyzer = HelmetComplianceAnalyzer(
        detector=_StubHelmetDetector(
            [
                (HelmetStatus.HELMET, 0.92, BoundingBox(20, 10, 70, 60)),
                (HelmetStatus.NO_HELMET, 0.87, BoundingBox(75, 12, 125, 62)),
            ]
        ),
        confidence_threshold=0.60,
    )
    res_multi = multi_analyzer.assess_vehicle(
        frame=sharp,
        tracking_id="JPR01-000010",
        vehicle_class=VehicleClass.MOTORCYCLE,
        vehicle_bbox=bike_box,
    )
    assert res_multi.decision == HelmetReviewDecision.VIOLATION_CONFIRMED
    assert res_multi.rider_count == 2
    assert res_multi.no_helmet_count == 1
    assert res_multi.requires_manual_review is False

    # Low confidence no_helmet -> routed to manual review, NOT confirmed violation
    low_conf_analyzer = HelmetComplianceAnalyzer(
        detector=_StubHelmetDetector(
            [(HelmetStatus.NO_HELMET, 0.45, BoundingBox(30, 10, 80, 60))]
        ),
        confidence_threshold=0.60,
    )
    res_low = low_conf_analyzer.assess_vehicle(
        frame=sharp,
        tracking_id="JPR01-000011",
        vehicle_class=VehicleClass.SCOOTER,
        vehicle_bbox=bike_box,
    )
    assert res_low.decision == HelmetReviewDecision.UNCERTAIN_NEEDS_REVIEW
    assert res_low.requires_manual_review is True

    # Completely flat/blurry frame -> rejected by quality gate
    blurry = np.full((480, 640, 3), 120, dtype=np.uint8)
    res_blur = multi_analyzer.assess_vehicle(
        frame=blurry,
        tracking_id="JPR01-000012",
        vehicle_class=VehicleClass.MOTORCYCLE,
        vehicle_bbox=bike_box,
    )
    assert res_blur.decision == HelmetReviewDecision.UNCERTAIN_NEEDS_REVIEW
    assert res_blur.requires_manual_review is True

    # Non-two-wheeler -> not applicable
    res_car = multi_analyzer.assess_vehicle(
        frame=sharp,
        tracking_id="JPR01-000013",
        vehicle_class=VehicleClass.CAR,
        vehicle_bbox=bike_box,
    )
    assert res_car.decision == HelmetReviewDecision.NOT_APPLICABLE


def test_seatbelt_angle_glare_and_confidence_gating() -> None:
    """Seatbelt analyzer must require front view, sharp lighting, and high confidence."""
    sharp = _sharp_synthetic_frame()
    car_box = BoundingBox(120, 100, 420, 340)

    analyzer = SeatbeltComplianceAnalyzer(
        detector=_StubSeatbeltDetector(SeatbeltStatus.NO_SEATBELT, 0.88),
        confidence_threshold=0.70,
    )
    ok_res = analyzer.assess_vehicle(
        frame=sharp,
        tracking_id="JPR01-000020",
        vehicle_class=VehicleClass.CAR,
        vehicle_bbox=car_box,
        camera_supports_front_cabin_view=True,
    )
    assert ok_res.decision == SeatbeltReviewDecision.VIOLATION_CONFIRMED
    assert ok_res.requires_manual_review is False

    # Rear-facing camera angle -> not applicable
    rear_res = analyzer.assess_vehicle(
        frame=sharp,
        tracking_id="JPR01-000021",
        vehicle_class=VehicleClass.CAR,
        vehicle_bbox=car_box,
        camera_supports_front_cabin_view=False,
    )
    assert rear_res.decision == SeatbeltReviewDecision.NOT_APPLICABLE

    # Washed-out glare windshield -> uncertain manual review
    glare = np.full((480, 640, 3), 252, dtype=np.uint8)
    glare_res = analyzer.assess_vehicle(
        frame=glare,
        tracking_id="JPR01-000022",
        vehicle_class=VehicleClass.CAR,
        vehicle_bbox=car_box,
        camera_supports_front_cabin_view=True,
    )
    assert glare_res.decision == SeatbeltReviewDecision.UNCERTAIN_NEEDS_REVIEW
    assert glare_res.requires_manual_review is True


def test_evidence_packaging_tamper_detection_and_retention(tmp_path: Path) -> None:
    """EvidencePackager should write verifiable bundles and prune expired folders."""
    base_dir = tmp_path / "evidence"
    packager = EvidencePackager(base_path=base_dir, save_video_clips=True, clip_fps=5.0)
    frame = _sharp_synthetic_frame()
    plate_crop = frame[260:300, 220:320].copy()
    now = datetime(2026, 12, 4, 9, 30, 0, tzinfo=timezone.utc)

    buffered = [
        FramePacket(
            camera_id="JPR-CAM-001",
            frame_index=i + 1,
            timestamp_utc=now + timedelta(milliseconds=200 * i),
            frame=frame,
            width=640,
            height=480,
            source_fps=5.0,
        )
        for i in range(4)
    ]

    result = packager.create_package(
        EvidencePackageRequest(
            violation_ref="JPR-2026-000001",
            camera_id="JPR-CAM-001",
            violation_type="no_helmet",
            detected_at=now,
            confidence=0.89,
            ai_model_version="helmet-yolo-v1",
            tracking_id="JPR01-000010",
            original_frame=frame,
            vehicle_bbox=BoundingBox(180, 140, 380, 380),
            plate_crop=plate_crop,
            buffered_frames=buffered,
            plate_text="RJ14CA1234",
        )
    )

    assert (base_dir / result.original_image_path).exists()
    assert (base_dir / result.annotated_image_path).exists()
    assert result.vehicle_crop_path is not None
    assert (base_dir / result.vehicle_crop_path).exists()
    assert result.plate_image_path is not None
    assert (base_dir / result.plate_image_path).exists()
    assert result.video_clip_path is not None
    assert (base_dir / result.video_clip_path).exists()

    manifest = base_dir / result.manifest_path
    ok, msg = verify_evidence_integrity(manifest)
    assert ok is True
    assert msg == "ok"

    # Tamper with original.jpg and verify integrity check catches it
    orig_file = base_dir / result.original_image_path
    orig_file.write_bytes(orig_file.read_bytes() + b"\x00")
    tampered_ok, tampered_msg = verify_evidence_integrity(manifest)
    assert tampered_ok is False
    assert "Tampered artifact detected" in tampered_msg

    # Verify retention prunes expired date directories
    old_dir = base_dir / "2020-01-01" / "JPR-CAM-001" / "OLD-REF"
    old_dir.mkdir(parents=True)
    (old_dir / "original.jpg").write_bytes(b"old")
    removed = enforce_storage_retention(base_dir, retention_days=30, max_storage_gb=20.0)
    assert removed >= 1
    assert not (base_dir / "2020-01-01").exists()
