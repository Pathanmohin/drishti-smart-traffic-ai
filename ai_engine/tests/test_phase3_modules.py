"""Unit tests for Phase 3 AI modules: Vehicle Detection, ByteTrack, and ANPR."""

from datetime import datetime, timedelta, timezone
from typing import Tuple

import cv2
import numpy as np

from ai_engine.core.device import select_inference_device
from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.number_plate.anpr_pipeline import (
    ANPRPipeline,
    BasePlateDetector,
    BasePlateOCR,
    PlateCandidate,
    _extract_best_plate_from_lines,
)
from ai_engine.number_plate.color_classifier import classify_plate_color
from ai_engine.number_plate.normalizer import normalize_indian_plate
from ai_engine.number_plate.preprocessor import enhance_plate_image
from ai_engine.tracking.bytetrack_tracker import ByteTrackVehicleTracker
from ai_engine.vehicle_detection.base import (
    VehicleDetection,
    draw_vehicle_detections,
)


def test_device_selector_cpu_override() -> None:
    """Explicit CPU preference must always resolve to 'cpu'."""
    assert select_inference_device("cpu") == "cpu"
    assert select_inference_device("auto") in ("mps", "cpu")


def test_bounding_box_iou_and_crop() -> None:
    """BoundingBox IoU and cropping should compute accurately within frame bounds."""
    a = BoundingBox(10, 10, 110, 110)
    b = BoundingBox(60, 60, 160, 160)
    # Intersection 50x50=2500, Union 10000+10000-2500=17500
    assert abs(a.iou(b) - (2500.0 / 17500.0)) < 1e-5

    frame = np.zeros((200, 200, 3), dtype=np.uint8)
    crop = a.crop(frame, padding=5)
    assert crop.shape == (110, 110, 3)


def test_bytetrack_deduplicates_and_survives_occlusion() -> None:
    """Tracker should emit is_new once per vehicle ID and survive brief occlusion."""
    tracker = ByteTrackVehicleTracker(
        high_thresh=0.5,
        low_thresh=0.2,
        iou_threshold=0.2,
        max_age=5,
        min_hits=2,
        camera_prefix="JPR01",
    )
    t0 = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)

    det_f1 = [
        VehicleDetection(
            vehicle_class=VehicleClass.MOTORCYCLE,
            raw_label="motorcycle",
            confidence=0.88,
            bbox=BoundingBox(100, 100, 180, 220),
            detected_at=t0,
        )
    ]
    det_f2 = [
        VehicleDetection(
            vehicle_class=VehicleClass.MOTORCYCLE,
            raw_label="motorcycle",
            confidence=0.86,
            bbox=BoundingBox(112, 104, 192, 224),
            detected_at=t0 + timedelta(milliseconds=200),
        )
    ]
    # Frame 3: partial occlusion drops confidence into ByteTrack Stage-2 low_thresh band
    det_f3 = [
        VehicleDetection(
            vehicle_class=VehicleClass.MOTORCYCLE,
            raw_label="motorcycle",
            confidence=0.31,
            bbox=BoundingBox(124, 108, 204, 228),
            detected_at=t0 + timedelta(milliseconds=400),
        )
    ]

    out1 = tracker.update(det_f1, t0)
    assert out1 == []  # min_hits=2 suppresses single-frame jitter

    out2 = tracker.update(det_f2, t0 + timedelta(milliseconds=200))
    assert len(out2) == 1
    tid = out2[0].tracking_id
    assert out2[0].is_new is True

    out3 = tracker.update(det_f3, t0 + timedelta(milliseconds=400))
    assert len(out3) == 1
    assert out3[0].tracking_id == tid
    assert out3[0].is_new is False
    assert len(out3[0].trail) == 3

    tracker.attach_plate(tid, "RJ14CA1234", 0.91)
    assert out3[0].plate_text == "RJ14CA1234"


def test_indian_plate_normalization() -> None:
    """Normalizer should validate all Indian plate categories and reject incomplete ones."""
    # Standard state RTOs (including RJ60, RJ14CJ4151, hyphenated, no-spaces, similar chars)
    for raw, expected, fmt in [
        ("RJ14 AB 1234", "RJ14AB1234", "standard"),
        ("RJ14CJ4151", "RJ14CJ4151", "standard"),
        ("RJ60 AB 1234", "RJ60AB1234", "standard"),
        ("DL01 CA 9876", "DL01CA9876", "standard"),
        ("HR26 DE 4567", "HR26DE4567", "standard"),
        ("MH12 EF 7890", "MH12EF7890", "standard"),
        ("UP32 XY 9999", "UP32XY9999", "standard"),
        ("RJ14A1234", "RJ14A1234", "standard"),
        ("RJ-14-AB-1234", "RJ14AB1234", "standard"),
        ("IND RJ-14 CA 12O4", "RJ14CA1204", "standard"),
        ("RJ14 OI 1234", "RJ14OI1234", "standard"),
        ("22 BH 1234 AB", "22BH1234AB", "bh_series"),
        ("25 BH 3456 GH", "25BH3456GH", "bh_series"),
        ("199 CD 1234", "199CD1234", "diplomatic"),
        ("25A 123456", "25A123456", "military"),
        ("RJ14 TEMP 1234", "RJ14TEMP1234", "temporary"),
        ("RJ14 TC 1234", "RJ14TC1234", "trade_certificate"),
    ]:
        res = normalize_indian_plate(raw)
        assert res.normalized_text == expected, f"Failed on {raw}: {res}"
        assert res.is_valid_indian_format is True, f"Expected valid on {raw}"
        assert res.format_type == fmt

    # RJ14 must resolve to Rajasthan & Jaipur RTO
    rj14 = normalize_indian_plate("RJ14CJ4151")
    assert rj14.state_name == "Rajasthan"
    assert rj14.rto_office is not None and "Jaipur" in rj14.rto_office

    # Incomplete plate MUST NOT be converted into a valid registration
    incomplete = normalize_indian_plate("RJ14 AB 12")
    assert incomplete.is_valid_indian_format is False
    assert incomplete.format_type == "unrecognized"

    # Non-Indian invalid prefix must stay invalid
    res_bad = normalize_indian_plate("XX14AB1234")
    assert res_bad.is_valid_indian_format is False


class _StubPlateDetector(BasePlateDetector):
    def detect_plates(self, vehicle_crop: np.ndarray) -> list[PlateCandidate]:
        h, w = vehicle_crop.shape[:2]
        return [
            PlateCandidate(
                bbox=BoundingBox(w * 0.2, h * 0.6, w * 0.8, h * 0.9),
                detector_confidence=0.92,
            )
        ]


class _StubOCR(BasePlateOCR):
    def __init__(self, text: str, conf: float) -> None:
        self._text = text
        self._conf = conf

    @property
    def engine_name(self) -> str:
        return "stub-ocr"

    def read_text(self, plate_image: np.ndarray) -> Tuple[str, float]:
        return self._text, self._conf


def test_anpr_pipeline_confidence_and_format_gating() -> None:
    """Low-confidence or invalid-format OCR reads must trigger manual review."""
    frame = np.full((300, 400, 3), 180, dtype=np.uint8)
    cv2.putText(frame, "RJ14AB1234", (120, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (10, 10, 10), 2)
    veh_box = BoundingBox(50, 40, 350, 260)

    # High confidence + valid plate -> auto accepted
    high_pipe = ANPRPipeline(
        plate_detector=_StubPlateDetector(),
        ocr_engine=_StubOCR("RJ 14 AB 1234", 0.91),
        confidence_threshold=0.65,
    )
    high_res = high_pipe.recognize_vehicle_plate(frame, veh_box)
    assert high_res.normalized_plate == "RJ14AB1234"
    assert high_res.needs_manual_review is False
    assert high_res.enhanced_plate_crop is not None

    # Low confidence -> flagged for manual review
    low_pipe = ANPRPipeline(
        plate_detector=_StubPlateDetector(),
        ocr_engine=_StubOCR("RJ14AB1234", 0.42),
        confidence_threshold=0.65,
    )
    low_res = low_pipe.recognize_vehicle_plate(frame, veh_box)
    assert low_res.needs_manual_review is True

    # High confidence but partial/garbled plate -> flagged for manual review
    bad_fmt_pipe = ANPRPipeline(
        plate_detector=_StubPlateDetector(),
        ocr_engine=_StubOCR("XX9", 0.95),
        confidence_threshold=0.65,
    )
    bad_res = bad_fmt_pipe.recognize_vehicle_plate(frame, veh_box)
    assert bad_res.needs_manual_review is True


def test_enhance_and_draw_annotations() -> None:
    """Plate enhancer and frame box annotator should produce valid BGR images."""
    crop = np.full((30, 120, 3), 140, dtype=np.uint8)
    enhanced = enhance_plate_image(crop, target_min_height=112)
    assert enhanced.shape[0] == 112
    assert enhanced.ndim == 3

    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    det = VehicleDetection(
        vehicle_class=VehicleClass.CAR,
        raw_label="car",
        confidence=0.95,
        bbox=BoundingBox(20, 30, 160, 140),
        detected_at=datetime.now(timezone.utc),
    )
    annotated = draw_vehicle_detections(frame, [det], track_ids=["JPR01-000001"])
    assert annotated.shape == frame.shape
    assert not np.array_equal(annotated, frame)


def test_partial_clipped_plate_01C06187_rejected() -> None:
    """Clipped RTO read like 01C06187 must NOT masquerade as a military plate."""
    res = normalize_indian_plate("01C06187")
    assert res.is_valid_indian_format is False
    assert res.format_type == "unrecognized"

    mil = normalize_indian_plate("25A 123456")
    assert mil.is_valid_indian_format is True
    assert mil.format_type == "military"


def test_two_line_plate_grouping_and_color_classification() -> None:
    """Two-line OCR fragments should merge into valid Indian plate and classify colors."""
    raw, conf, norm = _extract_best_plate_from_lines(
        [("IND", 0.99), ("RJ14 CJ", 0.91), ("4151", 0.93), ("JAIPUR", 0.85)]
    )
    assert norm.normalized_text == "RJ14CJ4151"
    assert norm.is_valid_indian_format is True
    assert conf > 0.90

    # Green EV plate (BGR green ~ [60, 200, 50])
    green_plate = np.full((60, 180, 3), (50, 190, 50), dtype=np.uint8)
    ev_cls = classify_plate_color(green_plate)
    assert ev_cls.color_scheme == "green_ev"
    assert ev_cls.vehicle_category == "electric"

    # Yellow commercial plate (BGR yellow ~ [30, 210, 220])
    yellow_plate = np.full((60, 180, 3), (30, 210, 220), dtype=np.uint8)
    comm_cls = classify_plate_color(yellow_plate)
    assert comm_cls.color_scheme == "yellow_black"
    assert comm_cls.vehicle_category == "commercial"


def test_triple_riding_person_overlap_rule() -> None:
    """Two-wheeler overlapping >=3 person detections should flag triple_riding."""
    from ai_engine.vehicle_detection.rider_rules import assess_triple_riding

    bike = BoundingBox(100, 180, 260, 320)
    persons = [
        BoundingBox(110, 110, 155, 250),
        BoundingBox(155, 115, 200, 255),
        BoundingBox(195, 120, 245, 260),
        BoundingBox(400, 100, 450, 280),  # far pedestrian, ignored
    ]
    res = assess_triple_riding(VehicleClass.MOTORCYCLE, bike, persons)
    assert res.rider_count == 3
    assert res.is_triple_riding is True

    car_res = assess_triple_riding(VehicleClass.CAR, bike, persons)
    assert car_res.is_triple_riding is False
