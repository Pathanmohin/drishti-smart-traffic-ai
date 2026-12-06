"""ANPR pipeline: plate localization, image enhancement, multi-line OCR, color & RTO decoding."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import logging
import re
from typing import List, Optional, Tuple

import cv2
import numpy as np

from ai_engine.core.device import select_inference_device
from ai_engine.core.geometry import BoundingBox
from ai_engine.number_plate.color_classifier import (
    PlateColorClassification,
    classify_plate_color,
)
from ai_engine.number_plate.normalizer import (
    PlateNormalizationResult,
    normalize_indian_plate,
)
from ai_engine.number_plate.preprocessor import enhance_plate_image

logger = logging.getLogger(__name__)

# Matches embedded Indian plate patterns inside noisy multi-word OCR strings
EMBEDDED_PLATE_RE = re.compile(
    r"(?:[A-Z]{2}[0-9]{1,2}(?:TEMP|TC)?[A-Z]{0,3}[0-9]{4}|[0-9]{2}BH[0-9]{4}[A-Z]{1,2}|[0-9]{1,3}(?:CD|CC|UN)[0-9]{1,4}|[0-9]{2}[A-Z][0-9]{5,6})"
)


@dataclass
class PlateCandidate:
    """Detected license plate candidate region relative to the vehicle crop."""

    bbox: BoundingBox
    detector_confidence: float


@dataclass
class ANPRResult:
    """Complete ANPR result with crops, text, confidence, RTO & color metadata."""

    raw_text: str
    normalized_plate: str
    ocr_confidence: float
    detector_confidence: float
    needs_manual_review: bool
    is_valid_indian_format: bool
    format_type: str
    ocr_engine: str
    plate_bbox_in_frame: Optional[BoundingBox]
    original_plate_crop: Optional[np.ndarray]
    enhanced_plate_crop: Optional[np.ndarray]
    state_name: Optional[str] = None
    rto_office: Optional[str] = None
    plate_color_scheme: str = "unknown"
    plate_vehicle_category: str = "unknown"


class BasePlateDetector(ABC):
    """Abstract plate localizer operating inside a vehicle crop."""

    @abstractmethod
    def detect_plates(self, vehicle_crop: np.ndarray) -> List[PlateCandidate]:
        """Return candidate plate boxes within a vehicle crop."""


class ContourPlateCandidateDetector(BasePlateDetector):
    """Lightweight OpenCV edge/contour plate candidate detector."""

    def detect_plates(self, vehicle_crop: np.ndarray) -> List[PlateCandidate]:
        if vehicle_crop is None or vehicle_crop.size == 0:
            return []
        h, w = vehicle_crop.shape[:2]
        if h < 20 or w < 40:
            return []

        gray = cv2.cvtColor(vehicle_crop, cv2.COLOR_BGR2GRAY)
        filtered = cv2.bilateralFilter(gray, 9, 50, 50)
        edges = cv2.Canny(filtered, 60, 180)
        contours, _ = cv2.findContours(
            edges, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE
        )

        candidates: List[PlateCandidate] = []
        for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:30]:
            x, y, cw, ch = cv2.boundingRect(cnt)
            if ch <= 0 or cw < w * 0.12 or cw > w * 0.88:
                continue
            aspect = cw / float(ch)
            if 1.3 <= aspect <= 6.2 and ch >= 12:
                # Expand slightly so leading/trailing characters (e.g. 'RJ') are not clipped
                pad_x = max(4.0, cw * 0.14)
                pad_y = max(3.0, ch * 0.18)
                candidates.append(
                    PlateCandidate(
                        bbox=BoundingBox(
                            x1=max(0.0, float(x) - pad_x),
                            y1=max(0.0, float(y) - pad_y),
                            x2=min(float(w), float(x + cw) + pad_x),
                            y2=min(float(h), float(y + ch) + pad_y),
                        ),
                        detector_confidence=0.60,
                    )
                )

        # Keep top 2 contour boxes and always include broad fallback plate regions
        top_contours = candidates[:2]
        top_contours.append(
            PlateCandidate(
                bbox=BoundingBox(
                    x1=w * 0.04,
                    y1=h * 0.25,
                    x2=w * 0.96,
                    y2=float(h),
                ),
                detector_confidence=0.45,
            )
        )
        top_contours.append(
            PlateCandidate(
                bbox=BoundingBox(x1=0.0, y1=0.0, x2=float(w), y2=float(h)),
                detector_confidence=0.35,
            )
        )
        return top_contours


class YOLOPlateDetector(BasePlateDetector):
    """Custom-trained YOLO license plate detector (MPS/CPU)."""

    def __init__(
        self,
        weights_path: str,
        confidence_threshold: float = 0.35,
        device_preference: str = "auto",
    ) -> None:
        self.weights_path = weights_path
        self.confidence_threshold = confidence_threshold
        self.device = select_inference_device(device_preference)
        self._model = None

    def _ensure_loaded(self) -> None:
        if self._model is None:
            from ultralytics import YOLO

            self._model = YOLO(self.weights_path)

    def detect_plates(self, vehicle_crop: np.ndarray) -> List[PlateCandidate]:
        if vehicle_crop is None or vehicle_crop.size == 0:
            return []
        self._ensure_loaded()
        assert self._model is not None
        results = self._model.predict(
            source=vehicle_crop,
            conf=self.confidence_threshold,
            imgsz=320,
            device=self.device,
            verbose=False,
        )
        candidates: List[PlateCandidate] = []
        if not results or results[0].boxes is None:
            return candidates
        for box in results[0].boxes:
            coords = box.xyxy[0].tolist()
            conf = float(box.conf[0].item())
            candidates.append(
                PlateCandidate(
                    bbox=BoundingBox(
                        x1=float(coords[0]),
                        y1=float(coords[1]),
                        x2=float(coords[2]),
                        y2=float(coords[3]),
                    ),
                    detector_confidence=round(conf, 4),
                )
            )
        candidates.sort(key=lambda c: c.detector_confidence, reverse=True)
        return candidates


class BasePlateOCR(ABC):
    """Abstract OCR engine returning text & confidence for a plate crop."""

    @property
    @abstractmethod
    def engine_name(self) -> str:
        """Identifier of the OCR backend."""

    @abstractmethod
    def read_text(self, plate_image: np.ndarray) -> Tuple[str, float]:
        """Extract registration text and confidence [0.0..1.0]."""

    def read_lines(self, image: np.ndarray) -> List[Tuple[str, float]]:
        """Optional multi-line OCR hook; defaults to single-line read_text."""
        text, conf = self.read_text(image)
        return [(text, conf)] if text else []


class RapidOCRPlateEngine(BasePlateOCR):
    """Apple Silicon compatible PaddleOCR PP-OCRv4 engine via rapidocr-onnxruntime."""

    def __init__(self) -> None:
        self._ocr = None

    @property
    def engine_name(self) -> str:
        return "rapidocr-onnxruntime"

    def _ensure_loaded(self) -> None:
        if self._ocr is None:
            from rapidocr_onnxruntime import RapidOCR

            self._ocr = RapidOCR()

    def read_lines(self, image: np.ndarray) -> List[Tuple[str, float]]:
        """Return all OCR text boxes sorted top-to-bottom, left-to-right."""
        if image is None or image.size == 0:
            return []
        self._ensure_loaded()
        assert self._ocr is not None

        result, _ = self._ocr(image)
        if not result:
            return []

        items_with_pos: List[Tuple[float, float, str, float]] = []
        for item in result:
            if len(item) >= 3:
                pts = item[0]
                txt = str(item[1]).strip()
                score = float(item[2])
                if txt and len(pts) >= 4:
                    avg_y = sum(float(p[1]) for p in pts) / len(pts)
                    avg_x = sum(float(p[0]) for p in pts) / len(pts)
                    items_with_pos.append((round(avg_y / 18.0), avg_x, txt, score))

        items_with_pos.sort(key=lambda t: (t[0], t[1]))
        return [(txt, score) for _, _, txt, score in items_with_pos]

    def read_text(self, plate_image: np.ndarray) -> Tuple[str, float]:
        lines = self.read_lines(plate_image)
        if not lines:
            return "", 0.0
        combined = " ".join(txt for txt, _ in lines)
        avg_conf = sum(score for _, score in lines) / len(lines)
        return combined, round(avg_conf, 4)


def _extract_best_plate_from_lines(
    lines: List[Tuple[str, float]],
) -> Tuple[str, float, PlateNormalizationResult]:
    """
    Evaluate single OCR lines, adjacent 2-line combinations (for two-wheeler/two-row
    Indian plates), and embedded plate substrings to pick the strongest match.
    """
    filtered = [
        (txt, conf)
        for txt, conf in lines
        if txt.strip().upper() not in {"IND", "INDIA", ""}
    ]
    if not filtered:
        return "", 0.0, normalize_indian_plate("")

    candidates: List[Tuple[str, float]] = list(filtered)
    # Adjacent 2-line combinations (e.g. "RJ14 AB" + "1234" or "RJ14" + "CJ4151")
    for i in range(len(filtered) - 1):
        t1, c1 = filtered[i]
        t2, c2 = filtered[i + 1]
        candidates.append((f"{t1} {t2}", round((c1 + c2) / 2.0, 4)))
    if len(filtered) >= 3:
        t_all = " ".join(t for t, _ in filtered)
        c_all = round(sum(c for _, c in filtered) / len(filtered), 4)
        candidates.append((t_all, c_all))

    best_raw = ""
    best_conf = 0.0
    best_norm = normalize_indian_plate("")
    best_score: Tuple[int, int, float] = (-1, -1, -1.0)

    for raw, conf in candidates:
        norm = normalize_indian_plate(raw)
        if not norm.is_valid_indian_format:
            # Also scan inside longer noisy OCR strings for an embedded Indian plate
            compact = re.sub(r"[^A-Z0-9]", "", raw.upper())
            m = EMBEDDED_PLATE_RE.search(compact)
            if m:
                embedded_norm = normalize_indian_plate(m.group(0))
                if embedded_norm.is_valid_indian_format:
                    norm = embedded_norm

        # Score: valid Indian format > known RTO/state > full >=10-char plate > confidence
        rank = (
            1 if norm.is_valid_indian_format else 0,
            1 if norm.state_name else 0,
            1 if len(norm.normalized_text) >= 10 else 0,
            conf,
        )
        if rank > best_score:
            best_score = rank
            best_raw = raw
            best_conf = conf
            best_norm = norm

    return best_raw, best_conf, best_norm


class ANPRPipeline:
    """End-to-end ANPR pipeline with multi-line Indian format matching & confidence gating."""

    def __init__(
        self,
        plate_detector: Optional[BasePlateDetector] = None,
        ocr_engine: Optional[BasePlateOCR] = None,
        confidence_threshold: float = 0.65,
    ) -> None:
        self.plate_detector = plate_detector or ContourPlateCandidateDetector()
        self.ocr_engine = ocr_engine or RapidOCRPlateEngine()
        self.confidence_threshold = confidence_threshold

    def recognize_vehicle_plate(
        self,
        frame: np.ndarray,
        vehicle_bbox: BoundingBox,
    ) -> ANPRResult:
        """Detect plate inside vehicle crop, enhance, run OCR, decode RTO/color, and gate."""
        vehicle_crop = vehicle_bbox.crop(frame, padding=6)
        if vehicle_crop.size == 0:
            return ANPRResult(
                raw_text="",
                normalized_plate="",
                ocr_confidence=0.0,
                detector_confidence=0.0,
                needs_manual_review=True,
                is_valid_indian_format=False,
                format_type="unrecognized",
                ocr_engine=self.ocr_engine.engine_name,
                plate_bbox_in_frame=None,
                original_plate_crop=None,
                enhanced_plate_crop=None,
            )

        candidates = self.plate_detector.detect_plates(vehicle_crop)
        best_result: Optional[ANPRResult] = None

        for candidate in candidates:
            orig_crop = candidate.bbox.crop(vehicle_crop, padding=4)
            if orig_crop.size == 0:
                continue
            enhanced = enhance_plate_image(orig_crop)

            # Evaluate both plain upscaled crop and contrast-enhanced crop so thin letters aren't lost
            ch, cw = orig_crop.shape[:2]
            plain_up = (
                cv2.resize(
                    orig_crop,
                    (max(1, int(round(cw * (112.0 / ch)))), 112),
                    interpolation=cv2.INTER_CUBIC,
                )
                if 0 < ch < 112
                else orig_crop
            )
            lines_enh = self.ocr_engine.read_lines(enhanced)
            raw_enh, conf_enh, norm_enh = _extract_best_plate_from_lines(lines_enh)

            lines_raw = self.ocr_engine.read_lines(plain_up)
            raw_raw, conf_raw, norm_raw = _extract_best_plate_from_lines(lines_raw)

            rank_enh = (
                1 if norm_enh.is_valid_indian_format else 0,
                1 if norm_enh.state_name else 0,
                1 if len(norm_enh.normalized_text) >= 10 else 0,
                conf_enh,
            )
            rank_raw = (
                1 if norm_raw.is_valid_indian_format else 0,
                1 if norm_raw.state_name else 0,
                1 if len(norm_raw.normalized_text) >= 10 else 0,
                conf_raw,
            )
            if rank_raw > rank_enh:
                raw_text, ocr_conf, norm = raw_raw, conf_raw, norm_raw
            else:
                raw_text, ocr_conf, norm = raw_enh, conf_enh, norm_enh

            color_info: PlateColorClassification = classify_plate_color(orig_crop)

            frame_box = BoundingBox(
                x1=vehicle_bbox.x1 + candidate.bbox.x1,
                y1=vehicle_bbox.y1 + candidate.bbox.y1,
                x2=vehicle_bbox.x1 + candidate.bbox.x2,
                y2=vehicle_bbox.y1 + candidate.bbox.y2,
            )

            needs_review = (
                ocr_conf < self.confidence_threshold
                or not norm.is_valid_indian_format
                or not norm.normalized_text
            )

            current = ANPRResult(
                raw_text=raw_text,
                normalized_plate=norm.normalized_text,
                ocr_confidence=ocr_conf,
                detector_confidence=candidate.detector_confidence,
                needs_manual_review=needs_review,
                is_valid_indian_format=norm.is_valid_indian_format,
                format_type=norm.format_type,
                ocr_engine=self.ocr_engine.engine_name,
                plate_bbox_in_frame=frame_box,
                original_plate_crop=orig_crop,
                enhanced_plate_crop=enhanced,
                state_name=norm.state_name,
                rto_office=norm.rto_office,
                plate_color_scheme=color_info.color_scheme,
                plate_vehicle_category=color_info.vehicle_category,
            )

            cur_rank = (
                1 if current.is_valid_indian_format else 0,
                1 if len(current.normalized_plate) >= 10 else 0,
                current.ocr_confidence,
            )
            best_rank = (
                (
                    1 if best_result.is_valid_indian_format else 0,
                    1 if len(best_result.normalized_plate) >= 10 else 0,
                    best_result.ocr_confidence,
                )
                if best_result is not None
                else (-1, -1, -1.0)
            )
            if best_result is None or cur_rank > best_rank:
                best_result = current
                if (
                    current.is_valid_indian_format
                    and len(current.normalized_plate) >= 10
                    and current.ocr_confidence >= 0.93
                ):
                    break

        if best_result is not None:
            return best_result

        return ANPRResult(
            raw_text="",
            normalized_plate="",
            ocr_confidence=0.0,
            detector_confidence=0.0,
            needs_manual_review=True,
            is_valid_indian_format=False,
            format_type="unrecognized",
            ocr_engine=self.ocr_engine.engine_name,
            plate_bbox_in_frame=None,
            original_plate_crop=None,
            enhanced_plate_crop=None,
        )
