"""Schemas for mobile camera live frame scanning and vehicle/ANPR results."""

from datetime import datetime
from typing import List, Optional
import uuid

from pydantic import BaseModel, Field


class NormalizedBox(BaseModel):
    """Normalized [0.0..1.0] bounding box for device-independent UI overlay."""

    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)
    x2: float = Field(ge=0.0, le=1.0)
    y2: float = Field(ge=0.0, le=1.0)


class ScannedVehicleDetection(BaseModel):
    """Single vehicle and decoded Indian ANPR result detected in a mobile frame."""

    vehicle_type: str
    confidence: float
    bbox_normalized: NormalizedBox
    raw_ocr_text: str = ""
    normalized_plate: str = ""
    ocr_confidence: float = 0.0
    needs_manual_review: bool = True
    format_type: str = "unrecognized"
    state_name: Optional[str] = None
    rto_office: Optional[str] = None
    plate_color_scheme: str = "unknown"
    plate_vehicle_category: str = "unknown"
    saved_vehicle_id: Optional[uuid.UUID] = None
    saved_plate_id: Optional[uuid.UUID] = None
    photo_saved: bool = False
    rider_count: int = 0
    triple_riding_detected: bool = False
    auto_violation_id: Optional[uuid.UUID] = None
    watchlist_hit: bool = False
    watchlist_category: Optional[str] = None
    watchlist_reason: Optional[str] = None
    repeat_offender: bool = False
    past_violation_count: int = 0
    deduplicated_cooldown: bool = False


class VideoFrameEvent(BaseModel):
    """Detection timeline entry extracted from an uploaded traffic video clip."""

    timestamp_sec: float
    vehicle_type: str
    confidence: float
    normalized_plate: str = ""
    rto_office: Optional[str] = None
    triple_riding_detected: bool = False
    saved_vehicle_id: Optional[uuid.UUID] = None


class VideoAnalyzeResponse(BaseModel):
    """Summary returned after analyzing an uploaded MP4/MOV traffic clip."""

    camera_id: uuid.UUID
    filename: str
    duration_seconds: float
    sampled_frames: int
    inference_ms: float
    total_vehicles_detected: int
    unique_plates: List[str] = Field(default_factory=list)
    triple_riding_count: int = 0
    events: List[VideoFrameEvent] = Field(default_factory=list)
    summary_message: str


class MobileFrameScanResponse(BaseModel):
    """Response payload returned to Flutter Mobile after scanning a camera frame."""

    camera_id: uuid.UUID
    frame_width: int
    frame_height: int
    inference_device: str
    inference_ms: float
    vehicle_count: int
    detections: List[ScannedVehicleDetection] = Field(default_factory=list)
    summary_message: str


class LiveScanFeedItem(BaseModel):
    """Telemetry summary for a live camera/mobile feed shown on Web Admin."""

    camera_id: uuid.UUID
    camera_code: str
    camera_name: str
    vehicle_count: int
    inference_device: str
    inference_ms: float
    detections: List[ScannedVehicleDetection] = Field(default_factory=list)
    updated_at: datetime
