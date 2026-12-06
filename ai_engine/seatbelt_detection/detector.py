"""Driver seat belt compliance analyzer with strict image-quality and angle gating."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional

import numpy as np

from ai_engine.core.device import select_inference_device
from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.core.quality import ImageQualityReport, evaluate_crop_quality


class SeatbeltStatus(str, Enum):
    """Predicted seat belt status inside windshield ROI."""

    SEATBELT_WORN = "seatbelt"
    NO_SEATBELT = "no_seatbelt"
    UNCLEAR = "unclear"


class SeatbeltReviewDecision(str, Enum):
    """Compliance decision ensuring unreliable visuals never confirm violations."""

    COMPLIANT = "compliant"
    VIOLATION_CONFIRMED = "violation_confirmed"
    UNCERTAIN_NEEDS_REVIEW = "uncertain_needs_review"
    NOT_APPLICABLE = "not_applicable"


@dataclass
class SeatbeltAssessment:
    """Driver seat belt evaluation result for a 4-wheeler."""

    tracking_id: str
    status: SeatbeltStatus
    decision: SeatbeltReviewDecision
    confidence: float
    requires_manual_review: bool
    windshield_bbox: Optional[BoundingBox] = None
    quality_report: Optional[ImageQualityReport] = None
    model_version: str = "unknown"
    reason: str = ""


class BaseSeatbeltDetector(ABC):
    """Abstract seat belt classifier operating on the windshield/cabin crop."""

    @property
    @abstractmethod
    def model_version(self) -> str:
        """Identifier of the seat belt detection model."""

    @abstractmethod
    def predict_seatbelt(self, cabin_crop_bgr: np.ndarray) -> tuple[SeatbeltStatus, float]:
        """Return (SeatbeltStatus, confidence) for a driver/windshield crop."""


class YOLOSeatbeltDetector(BaseSeatbeltDetector):
    """Ultralytics YOLO seat belt detector with Apple Silicon MPS + CPU fallback."""

    LABEL_MAP: Dict[str, SeatbeltStatus] = {
        "seatbelt": SeatbeltStatus.SEATBELT_WORN,
        "seat_belt": SeatbeltStatus.SEATBELT_WORN,
        "wearing_seatbelt": SeatbeltStatus.SEATBELT_WORN,
        "no_seatbelt": SeatbeltStatus.NO_SEATBELT,
        "no_seat_belt": SeatbeltStatus.NO_SEATBELT,
        "without_seatbelt": SeatbeltStatus.NO_SEATBELT,
    }

    def __init__(
        self,
        weights_path: str,
        confidence_threshold: float = 0.45,
        device_preference: str = "auto",
        version_tag: str = "seatbelt-yolo-v1",
    ) -> None:
        self.weights_path = weights_path
        self.confidence_threshold = confidence_threshold
        self.device = select_inference_device(device_preference)
        self._version_tag = version_tag
        self._model = None

    @property
    def model_version(self) -> str:
        return self._version_tag

    def _ensure_loaded(self) -> None:
        if self._model is None:
            from ultralytics import YOLO

            self._model = YOLO(self.weights_path)

    def predict_seatbelt(self, cabin_crop_bgr: np.ndarray) -> tuple[SeatbeltStatus, float]:
        if cabin_crop_bgr is None or cabin_crop_bgr.size == 0:
            return SeatbeltStatus.UNCLEAR, 0.0
        self._ensure_loaded()
        assert self._model is not None

        try:
            results = self._model.predict(
                source=cabin_crop_bgr,
                conf=self.confidence_threshold,
                imgsz=320,
                device=self.device,
                verbose=False,
            )
        except RuntimeError:
            if self.device == "mps":
                self.device = "cpu"
                results = self._model.predict(
                    source=cabin_crop_bgr,
                    conf=self.confidence_threshold,
                    imgsz=320,
                    device="cpu",
                    verbose=False,
                )
            else:
                raise

        if not results or results[0].boxes is None or len(results[0].boxes) == 0:
            return SeatbeltStatus.UNCLEAR, 0.0

        names = results[0].names or {}
        best_status = SeatbeltStatus.UNCLEAR
        best_conf = 0.0
        for box in results[0].boxes:
            cls_idx = int(box.cls[0].item())
            label = str(names.get(cls_idx, "")).strip().lower()
            conf = float(box.conf[0].item())
            if conf > best_conf:
                best_conf = conf
                best_status = self.LABEL_MAP.get(label, SeatbeltStatus.UNCLEAR)
        return best_status, round(best_conf, 4)


class SeatbeltComplianceAnalyzer:
    """
    Evaluates driver seat belt compliance only when camera angle & windshield
    visibility meet strict quality criteria; otherwise routes to manual review.
    """

    FOUR_WHEELER_CLASSES = {VehicleClass.CAR, VehicleClass.TRUCK, VehicleClass.BUS}

    def __init__(
        self,
        detector: BaseSeatbeltDetector,
        confidence_threshold: float = 0.70,
        min_blur_score: float = 45.0,
    ) -> None:
        self.detector = detector
        self.confidence_threshold = confidence_threshold
        self.min_blur_score = min_blur_score

    @staticmethod
    def extract_windshield_roi(vehicle_bbox: BoundingBox) -> BoundingBox:
        """Focus on upper cabin/windshield zone where driver torso & belt are visible."""
        return BoundingBox(
            x1=vehicle_bbox.x1 + vehicle_bbox.width * 0.10,
            y1=vehicle_bbox.y1 + vehicle_bbox.height * 0.12,
            x2=vehicle_bbox.x2 - vehicle_bbox.width * 0.10,
            y2=vehicle_bbox.y1 + vehicle_bbox.height * 0.62,
        )

    def assess_vehicle(
        self,
        *,
        frame: np.ndarray,
        tracking_id: str,
        vehicle_class: VehicleClass,
        vehicle_bbox: BoundingBox,
        camera_supports_front_cabin_view: bool = True,
    ) -> SeatbeltAssessment:
        """Assess seat belt compliance with strict quality & camera-angle checks."""
        if vehicle_class not in self.FOUR_WHEELER_CLASSES:
            return SeatbeltAssessment(
                tracking_id=tracking_id,
                status=SeatbeltStatus.UNCLEAR,
                decision=SeatbeltReviewDecision.NOT_APPLICABLE,
                confidence=0.0,
                requires_manual_review=False,
                model_version=self.detector.model_version,
                reason="not_four_wheeler",
            )

        if not camera_supports_front_cabin_view:
            return SeatbeltAssessment(
                tracking_id=tracking_id,
                status=SeatbeltStatus.UNCLEAR,
                decision=SeatbeltReviewDecision.NOT_APPLICABLE,
                confidence=0.0,
                requires_manual_review=False,
                model_version=self.detector.model_version,
                reason="unsuitable_camera_angle",
            )

        frame_h, frame_w = frame.shape[:2]
        windshield_box = self.extract_windshield_roi(vehicle_bbox).clamp(
            frame_w, frame_h
        )
        cabin_crop = windshield_box.crop(frame)

        quality = evaluate_crop_quality(
            cabin_crop,
            min_width=64,
            min_height=48,
            min_blur_score=self.min_blur_score,
            min_brightness=35.0,
            max_brightness=225.0,
        )
        if not quality.is_usable:
            return SeatbeltAssessment(
                tracking_id=tracking_id,
                status=SeatbeltStatus.UNCLEAR,
                decision=SeatbeltReviewDecision.UNCERTAIN_NEEDS_REVIEW,
                confidence=0.0,
                requires_manual_review=True,
                windshield_bbox=windshield_box,
                quality_report=quality,
                model_version=self.detector.model_version,
                reason=f"unreliable_visual_evidence:{quality.reason}",
            )

        status, conf = self.detector.predict_seatbelt(cabin_crop)
        if status == SeatbeltStatus.NO_SEATBELT:
            if conf >= self.confidence_threshold:
                return SeatbeltAssessment(
                    tracking_id=tracking_id,
                    status=status,
                    decision=SeatbeltReviewDecision.VIOLATION_CONFIRMED,
                    confidence=conf,
                    requires_manual_review=False,
                    windshield_bbox=windshield_box,
                    quality_report=quality,
                    model_version=self.detector.model_version,
                    reason="confirmed_no_seatbelt",
                )
            return SeatbeltAssessment(
                tracking_id=tracking_id,
                status=status,
                decision=SeatbeltReviewDecision.UNCERTAIN_NEEDS_REVIEW,
                confidence=conf,
                requires_manual_review=True,
                windshield_bbox=windshield_box,
                quality_report=quality,
                model_version=self.detector.model_version,
                reason="low_confidence_no_seatbelt",
            )

        if status == SeatbeltStatus.SEATBELT_WORN and conf >= self.confidence_threshold:
            return SeatbeltAssessment(
                tracking_id=tracking_id,
                status=status,
                decision=SeatbeltReviewDecision.COMPLIANT,
                confidence=conf,
                requires_manual_review=False,
                windshield_bbox=windshield_box,
                quality_report=quality,
                model_version=self.detector.model_version,
                reason="seatbelt_verified",
            )

        return SeatbeltAssessment(
            tracking_id=tracking_id,
            status=SeatbeltStatus.UNCLEAR,
            decision=SeatbeltReviewDecision.UNCERTAIN_NEEDS_REVIEW,
            confidence=conf,
            requires_manual_review=True,
            windshield_bbox=windshield_box,
            quality_report=quality,
            model_version=self.detector.model_version,
            reason="uncertain_cabin_prediction",
        )
