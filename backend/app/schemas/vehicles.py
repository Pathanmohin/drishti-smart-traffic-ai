"""Vehicle and ANPR observation schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid

from pydantic import BaseModel, Field


class VehiclePlateResponse(BaseModel):
    """ANPR plate reading linked to a vehicle and camera."""

    id: uuid.UUID
    camera_id: uuid.UUID
    raw_ocr_text: str
    normalized_plate: str
    ocr_confidence: float
    needs_manual_review: bool
    plate_image_path: Optional[str] = None
    has_photo: bool = False
    ocr_engine: str
    detected_at: datetime


class VehicleResponse(BaseModel):
    """Tracked vehicle summary."""

    id: uuid.UUID
    registration_number: Optional[str] = None
    vehicle_type: str
    make_model: Optional[str] = None
    color: Optional[str] = None
    first_detected_at: datetime
    last_detected_at: datetime
    total_detections: int
    latest_plate_id: Optional[uuid.UUID] = None
    has_photo: bool = False
    latest_photo_url: Optional[str] = None


class VehicleDetailResponse(VehicleResponse):
    """Vehicle record with recent ANPR plate readings."""

    plates: List[VehiclePlateResponse] = Field(default_factory=list)


class VehicleDetectionIngestRequest(BaseModel):
    """Payload submitted by the AI Engine when a tracked vehicle/plate is observed."""

    camera_id: uuid.UUID
    tracking_id: str = Field(min_length=1, max_length=64)
    vehicle_type: str = Field(min_length=2, max_length=32)
    confidence: float = Field(ge=0.0, le=1.0)
    bounding_box: Dict[str, Any] = Field(default_factory=dict)
    detected_at: Optional[datetime] = None
    raw_ocr_text: Optional[str] = Field(default=None, max_length=32)
    normalized_plate: Optional[str] = Field(default=None, max_length=32)
    ocr_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    needs_manual_review: bool = False
    ocr_engine: str = Field(default="rapidocr-onnxruntime", max_length=64)
    plate_image_path: Optional[str] = Field(default=None, max_length=512)


class VehicleDetectionIngestResponse(BaseModel):
    """Confirmation returned after deduplicated vehicle & detection ingestion."""

    detection_id: uuid.UUID
    vehicle_id: Optional[uuid.UUID] = None
    plate_id: Optional[uuid.UUID] = None
    deduplicated: bool


class VehicleUpdateRequest(BaseModel):
    """Manual correction payload to fix OCR plate mistakes or vehicle type."""

    registration_number: Optional[str] = Field(default=None, min_length=4, max_length=32)
    vehicle_type: Optional[str] = Field(default=None, min_length=2, max_length=32)
