"""Two-wheeler rider helmet detection, rider association, and quality gating."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
import logging
from typing import Dict, List, Optional

import numpy as np

from ai_engine.core.device import select_inference_device
from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.core.quality import ImageQualityReport, evaluate_crop_quality

logger = logging.getLogger(__name__)


class HelmetStatus(str, Enum):
    """Per-rider helmet classification status."""

    HELMET = "helmet"
    NO_HELMET = "no_helmet"
    UNCLEAR = "unclear"


class HelmetReviewDecision(str, Enum):
    """Actionable decision respecting evidence-quality safeguards."""

    COMPLIANT = "compliant"
    VIOLATION_CONFIRMED = "violation_confirmed"
    UNCERTAIN_NEEDS_REVIEW = "uncertain_needs_review"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class RiderHelmetObservation:
    """Single rider or head observation associated with a two-wheeler."""

    status: HelmetStatus
    confidence: float
    bbox_in_frame: BoundingBox
    quality_ok: bool


@dataclass
class VehicleHelmetAssessment:
    """Aggregated helmet compliance assessment for one tracked two-wheeler."""

    tracking_id: str
    decision: HelmetReviewDecision
    rider_count: int
    no_helmet_count: int
    max_violation_confidence: float
    requires_manual_review: bool
    observations: List[RiderHelmetObservation] = field(default_factory=list)
    quality_report: Optional[ImageQualityReport] = None
    model_version: str = "unknown"
    reason: str = ""


class BaseHelmetDetector(ABC):
    """Abstract helmet detector operating on a motorcycle/scooter frame region."""

    @property
    @abstractmethod
    def model_version(self) -> str:
        """Identifier of the helmet detection model."""

    @abstractmethod
    def detect_riders(
        self, rider_region_bgr: np.ndarray
    ) -> List[tuple[HelmetStatus, float, BoundingBox]]:
        """
        Return list of (HelmetStatus, confidence, bbox_relative_to_crop)
        for each detected rider/head inside the two-wheeler region.
        """


class YOLOHelmetDetector(BaseHelmetDetector):
    """Ultralytics YOLO helmet detector with Apple Silicon MPS + CPU fallback."""

    DEFAULT_LABELS: Dict[str, HelmetStatus] = {
        "helmet": HelmetStatus.HELMET,
        "with_helmet": HelmetStatus.HELMET,
        "with helmet": HelmetStatus.HELMET,
        "no_helmet": HelmetStatus.NO_HELMET,
        "without_helmet": HelmetStatus.NO_HELMET,
        "without helmet": HelmetStatus.NO_HELMET,
        "no helmet": HelmetStatus.NO_HELMET,
    }

    def __init__(
        self,
        weights_path: str,
        confidence_threshold: float = 0.40,
        device_preference: str = "auto",
        version_tag: str = "helmet-yolo-v1",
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

    def detect_riders(
        self, rider_region_bgr: np.ndarray
    ) -> List[tuple[HelmetStatus, float, BoundingBox]]:
        if rider_region_bgr is None or rider_region_bgr.size == 0:
            return []
        self._ensure_loaded()
        assert self._model is not None

        try:
            results = self._model.predict(
                source=rider_region_bgr,
                conf=self.confidence_threshold,
                imgsz=320,
                device=self.device,
                verbose=False,
            )
        except RuntimeError:
            if self.device == "mps":
                self.device = "cpu"
                results = self._model.predict(
                    source=rider_region_bgr,
                    conf=self.confidence_threshold,
                    imgsz=320,
                    device="cpu",
                    verbose=False,
                )
            else:
                raise

        findings: List[tuple[HelmetStatus, float, BoundingBox]] = []
        if not results or results[0].boxes is None:
            return findings
        names = results[0].names or {}
        for box in results[0].boxes:
            cls_idx = int(box.cls[0].item())
            label = str(names.get(cls_idx, "")).strip().lower()
            status = self.DEFAULT_LABELS.get(label, HelmetStatus.UNCLEAR)
            conf = float(box.conf[0].item())
            coords = box.xyxy[0].tolist()
            findings.append(
                (
                    status,
                    round(conf, 4),
                    BoundingBox(
                        x1=float(coords[0]),
                        y1=float(coords[1]),
                        x2=float(coords[2]),
                        y2=float(coords[3]),
                    ),
                )
            )
        return findings


class HelmetComplianceAnalyzer:
    """
    Associates helmet predictions with the correct two-wheeler riders and gates
    unclear or low-confidence crops to manual review instead of false violations.
    """

    TWO_WHEELER_CLASSES = {VehicleClass.MOTORCYCLE, VehicleClass.SCOOTER}

    def __init__(
        self,
        detector: BaseHelmetDetector,
        confidence_threshold: float = 0.60,
        min_blur_score: float = 35.0,
    ) -> None:
        self.detector = detector
        self.confidence_threshold = confidence_threshold
        self.min_blur_score = min_blur_score

    @staticmethod
    def expand_rider_roi(
        vehicle_bbox: BoundingBox, frame_width: int, frame_height: int
    ) -> BoundingBox:
        """Expand upward slightly above motorcycle bbox to ensure rider heads are included."""
        expand_top = vehicle_bbox.height * 0.35
        expand_side = vehicle_bbox.width * 0.10
        return BoundingBox(
            x1=vehicle_bbox.x1 - expand_side,
            y1=vehicle_bbox.y1 - expand_top,
            x2=vehicle_bbox.x2 + expand_side,
            y2=vehicle_bbox.y2,
        ).clamp(frame_width, frame_height)

    def assess_vehicle(
        self,
        *,
        frame: np.ndarray,
        tracking_id: str,
        vehicle_class: VehicleClass,
        vehicle_bbox: BoundingBox,
    ) -> VehicleHelmetAssessment:
        """Evaluate helmet compliance for one tracked two-wheeler."""
        if vehicle_class not in self.TWO_WHEELER_CLASSES:
            return VehicleHelmetAssessment(
                tracking_id=tracking_id,
                decision=HelmetReviewDecision.NOT_APPLICABLE,
                rider_count=0,
                no_helmet_count=0,
                max_violation_confidence=0.0,
                requires_manual_review=False,
                model_version=self.detector.model_version,
                reason="not_two_wheeler",
            )

        frame_h, frame_w = frame.shape[:2]
        roi_box = self.expand_rider_roi(vehicle_bbox, frame_w, frame_h)
        roi_crop = roi_box.crop(frame)
        quality = evaluate_crop_quality(
            roi_crop,
            min_width=40,
            min_height=40,
            min_blur_score=self.min_blur_score,
        )

        if not quality.is_usable:
            return VehicleHelmetAssessment(
                tracking_id=tracking_id,
                decision=HelmetReviewDecision.UNCERTAIN_NEEDS_REVIEW,
                rider_count=0,
                no_helmet_count=0,
                max_violation_confidence=0.0,
                requires_manual_review=True,
                quality_report=quality,
                model_version=self.detector.model_version,
                reason=f"unclear_image:{quality.reason}",
            )

        raw_riders = self.detector.detect_riders(roi_crop)
        if not raw_riders:
            return VehicleHelmetAssessment(
                tracking_id=tracking_id,
                decision=HelmetReviewDecision.UNCERTAIN_NEEDS_REVIEW,
                rider_count=0,
                no_helmet_count=0,
                max_violation_confidence=0.0,
                requires_manual_review=True,
                quality_report=quality,
                model_version=self.detector.model_version,
                reason="no_rider_head_detected",
            )

        observations: List[RiderHelmetObservation] = []
        confirmed_no_helmet = 0
        uncertain_no_helmet = 0
        max_no_helmet_conf = 0.0

        for status, conf, rel_box in raw_riders:
            abs_box = BoundingBox(
                x1=roi_box.x1 + rel_box.x1,
                y1=roi_box.y1 + rel_box.y1,
                x2=roi_box.x1 + rel_box.x2,
                y2=roi_box.y1 + rel_box.y2,
            ).clamp(frame_w, frame_h)

            # Associate rider horizontally with the motorcycle box to ignore nearby pedestrians
            rider_cx, _ = abs_box.center
            belongs_to_vehicle = (
                roi_box.x1 <= rider_cx <= roi_box.x2
                and abs_box.y1 <= vehicle_bbox.y2
            )
            if not belongs_to_vehicle:
                continue

            observations.append(
                RiderHelmetObservation(
                    status=status,
                    confidence=conf,
                    bbox_in_frame=abs_box,
                    quality_ok=quality.is_usable,
                )
            )

            if status == HelmetStatus.NO_HELMET:
                max_no_helmet_conf = max(max_no_helmet_conf, conf)
                if conf >= self.confidence_threshold:
                    confirmed_no_helmet += 1
                else:
                    uncertain_no_helmet += 1
            elif status == HelmetStatus.UNCLEAR:
                uncertain_no_helmet += 1

        if confirmed_no_helmet > 0:
            return VehicleHelmetAssessment(
                tracking_id=tracking_id,
                decision=HelmetReviewDecision.VIOLATION_CONFIRMED,
                rider_count=len(observations),
                no_helmet_count=confirmed_no_helmet,
                max_violation_confidence=max_no_helmet_conf,
                requires_manual_review=False,
                observations=observations,
                quality_report=quality,
                model_version=self.detector.model_version,
                reason="confirmed_no_helmet_rider",
            )

        if uncertain_no_helmet > 0 or not observations:
            return VehicleHelmetAssessment(
                tracking_id=tracking_id,
                decision=HelmetReviewDecision.UNCERTAIN_NEEDS_REVIEW,
                rider_count=len(observations),
                no_helmet_count=0,
                max_violation_confidence=max_no_helmet_conf,
                requires_manual_review=True,
                observations=observations,
                quality_report=quality,
                model_version=self.detector.model_version,
                reason="low_confidence_or_unclear_rider",
            )

        return VehicleHelmetAssessment(
            tracking_id=tracking_id,
            decision=HelmetReviewDecision.COMPLIANT,
            rider_count=len(observations),
            no_helmet_count=0,
            max_violation_confidence=0.0,
            requires_manual_review=False,
            observations=observations,
            quality_report=quality,
            model_version=self.detector.model_version,
            reason="all_riders_helmeted",
        )
