"""Schemas for traffic violations, evidence artifacts, officer reviews, and dashboard KPIs."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
import uuid

from pydantic import BaseModel, Field

ReviewActionLiteral = Literal[
    "approved",
    "rejected",
    "manual_verification_required",
]


class EvidenceResponse(BaseModel):
    """Tamper-evident media bundle metadata linked to a violation."""

    id: uuid.UUID
    violation_id: uuid.UUID
    original_image_path: str
    annotated_image_path: Optional[str] = None
    vehicle_crop_path: Optional[str] = None
    plate_image_path: Optional[str] = None
    video_clip_path: Optional[str] = None
    checksum: str
    model_version: str
    retention_until: Optional[datetime] = None
    created_at: datetime


class EvidenceIntegrityResponse(BaseModel):
    """Result of verifying evidence artifact SHA-256 hashes against stored checksum."""

    evidence_id: uuid.UUID
    verified: bool
    message: str
    stored_checksum: str


class ViolationReviewItemResponse(BaseModel):
    """Historical officer review entry on a violation."""

    id: uuid.UUID
    reviewer_id: uuid.UUID
    reviewer_name: Optional[str] = None
    action: str
    previous_status: str
    new_status: str
    remarks: Optional[str] = None
    reviewed_at: datetime


class ViolationCreateRequest(BaseModel):
    """Payload submitted by the AI Engine when a violation and evidence bundle are captured."""

    camera_id: uuid.UUID
    tracking_id: Optional[str] = Field(default=None, max_length=64)
    violation_type: str = Field(min_length=2, max_length=64)
    detected_at: Optional[datetime] = None
    confidence: float = Field(ge=0.0, le=1.0)
    signal_state: Optional[str] = Field(default=None, max_length=32)
    review_status: Literal["pending", "manual_verification_required"] = "pending"
    vehicle_type: Optional[str] = Field(default=None, max_length=32)
    registration_number: Optional[str] = Field(default=None, max_length=32)
    raw_ocr_text: Optional[str] = Field(default=None, max_length=32)
    ocr_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    needs_plate_manual_review: bool = False
    is_demo_data: bool = False
    metadata_json: Dict[str, Any] = Field(default_factory=dict)

    # Evidence bundle paths and checksum
    original_image_path: str = Field(min_length=1, max_length=512)
    annotated_image_path: Optional[str] = Field(default=None, max_length=512)
    vehicle_crop_path: Optional[str] = Field(default=None, max_length=512)
    plate_image_path: Optional[str] = Field(default=None, max_length=512)
    video_clip_path: Optional[str] = Field(default=None, max_length=512)
    checksum: str = Field(min_length=16, max_length=128)
    model_version: str = Field(min_length=1, max_length=64)


class ViolationSummaryResponse(BaseModel):
    """Violation item returned in paginated list and dashboard recent tables."""

    id: uuid.UUID
    reference_code: str
    camera_id: uuid.UUID
    camera_name: Optional[str] = None
    camera_location: Optional[str] = None
    vehicle_id: Optional[uuid.UUID] = None
    registration_number: Optional[str] = None
    vehicle_type: Optional[str] = None
    tracking_id: Optional[str] = None
    violation_type: str
    detected_at: datetime
    confidence: float
    signal_state: Optional[str] = None
    evidence_id: Optional[uuid.UUID] = None
    review_status: str
    challan_status: str
    is_demo_data: bool
    created_at: datetime


class ViolationDetailResponse(ViolationSummaryResponse):
    """Detailed violation record with evidence bundle, metadata, and review history."""

    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    evidence: Optional[EvidenceResponse] = None
    reviews: List[ViolationReviewItemResponse] = Field(default_factory=list)
    vahan_preview: Optional[Dict[str, Any]] = None


class ViolationReviewRequest(BaseModel):
    """Authorized officer review decision and remarks."""

    action: ReviewActionLiteral
    remarks: Optional[str] = Field(default=None, max_length=1000)


class ViolationAppealRequest(BaseModel):
    """Appeal or correction submission for a reviewed violation."""

    remarks: str = Field(min_length=4, max_length=1000)


class ViolationStatisticsResponse(BaseModel):
    """Aggregated violation counters by status and category."""

    total: int
    pending: int
    manual_verification_required: int
    approved: int
    rejected: int
    appealed: int
    by_type: Dict[str, int] = Field(default_factory=dict)
    by_challan_status: Dict[str, int] = Field(default_factory=dict)
