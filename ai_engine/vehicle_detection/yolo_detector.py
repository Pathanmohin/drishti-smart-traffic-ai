"""Ultralytics YOLO vehicle detector optimized for Apple Silicon MPS + CPU fallback."""

from datetime import datetime
import logging
from typing import Dict, List, Optional

import numpy as np

from ai_engine.core.device import select_inference_device
from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.vehicle_detection.base import (
    BaseVehicleDetector,
    VehicleDetection,
    now_utc,
)

logger = logging.getLogger(__name__)

# Maps both COCO class names and Indian custom-trained class names
DEFAULT_LABEL_MAP: Dict[str, VehicleClass] = {
    "car": VehicleClass.CAR,
    "sedan": VehicleClass.CAR,
    "suv": VehicleClass.CAR,
    "motorcycle": VehicleClass.MOTORCYCLE,
    "motorbike": VehicleClass.MOTORCYCLE,
    "bike": VehicleClass.MOTORCYCLE,
    "scooter": VehicleClass.SCOOTER,
    "scooty": VehicleClass.SCOOTER,
    "moped": VehicleClass.SCOOTER,
    "bus": VehicleClass.BUS,
    "truck": VehicleClass.TRUCK,
    "lorry": VehicleClass.TRUCK,
    "auto": VehicleClass.AUTO_RICKSHAW,
    "auto_rickshaw": VehicleClass.AUTO_RICKSHAW,
    "autorickshaw": VehicleClass.AUTO_RICKSHAW,
    "rickshaw": VehicleClass.AUTO_RICKSHAW,
    "three_wheeler": VehicleClass.AUTO_RICKSHAW,
    "bicycle": VehicleClass.OTHER,
    "van": VehicleClass.OTHER,
}


class YOLOVehicleDetector(BaseVehicleDetector):
    """
    Prototype vehicle detector backed by Ultralytics YOLO.

    Licensing note: Ultralytics YOLO is AGPL-3.0 unless a commercial enterprise
    license is obtained. Keep inference isolated behind BaseVehicleDetector so
    an Apache-2.0/MIT model (e.g., RT-DETR/YOLOX) can replace it cleanly.
    """

    def __init__(
        self,
        weights_path: str = "yolov8n.pt",
        confidence_threshold: float = 0.45,
        inference_width: int = 640,
        device_preference: str = "auto",
        version_tag: str = "yolov8n-agpl-prototype",
        label_map: Optional[Dict[str, VehicleClass]] = None,
    ) -> None:
        self.weights_path = weights_path
        self.confidence_threshold = confidence_threshold
        self.inference_width = inference_width
        self.device = select_inference_device(device_preference)
        self._version_tag = version_tag
        self.label_map = label_map or DEFAULT_LABEL_MAP
        self._model = None

    @property
    def model_version(self) -> str:
        return self._version_tag

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from ultralytics import YOLO

        logger.info(
            "Loading YOLO vehicle detector (%s) on device=%s",
            self.weights_path,
            self.device,
        )
        self._model = YOLO(self.weights_path)

    def detect(
        self,
        frame: np.ndarray,
        detected_at: Optional[datetime] = None,
    ) -> List[VehicleDetection]:
        """Run inference on a single BGR frame and return mapped VehicleDetections."""
        detections, _ = self.detect_vehicles_and_persons(frame, detected_at=detected_at)
        return detections

    def detect_vehicles_and_persons(
        self,
        frame: np.ndarray,
        detected_at: Optional[datetime] = None,
    ) -> tuple[List[VehicleDetection], List[BoundingBox]]:
        """Run single-pass YOLO inference returning both vehicle detections and person boxes."""
        if frame is None or frame.size == 0:
            return [], []

        self._ensure_loaded()
        ts = detected_at or now_utc()
        assert self._model is not None

        try:
            results = self._model.predict(
                source=frame,
                conf=self.confidence_threshold,
                imgsz=self.inference_width,
                device=self.device,
                verbose=False,
            )
        except RuntimeError as exc:
            # Automatic CPU fallback if an Apple Silicon MPS op fails at runtime
            if self.device == "mps":
                logger.warning(
                    "MPS inference failed (%s); falling back to CPU.", exc
                )
                self.device = "cpu"
                results = self._model.predict(
                    source=frame,
                    conf=self.confidence_threshold,
                    imgsz=self.inference_width,
                    device="cpu",
                    verbose=False,
                )
            else:
                raise

        detections: List[VehicleDetection] = []
        person_boxes: List[BoundingBox] = []
        if not results:
            return detections, person_boxes

        result = results[0]
        names = result.names or {}
        if result.boxes is None:
            return detections, person_boxes

        for box in result.boxes:
            cls_idx = int(box.cls[0].item())
            raw_label = str(names.get(cls_idx, "")).strip().lower()
            conf = float(box.conf[0].item())
            if conf < self.confidence_threshold:
                continue

            coords = box.xyxy[0].tolist()
            bbox = BoundingBox(
                x1=float(coords[0]),
                y1=float(coords[1]),
                x2=float(coords[2]),
                y2=float(coords[3]),
            )

            if raw_label == "person":
                person_boxes.append(bbox)
                continue

            if raw_label not in self.label_map:
                continue

            detections.append(
                VehicleDetection(
                    vehicle_class=self.label_map[raw_label],
                    raw_label=raw_label,
                    confidence=round(conf, 4),
                    bbox=bbox,
                    detected_at=ts,
                    model_version=self.model_version,
                )
            )
        return detections, person_boxes
