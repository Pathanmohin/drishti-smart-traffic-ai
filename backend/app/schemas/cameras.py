"""Camera and region (ROI) Pydantic schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional
import uuid

from pydantic import BaseModel, Field

CameraSourceLiteral = Literal["rtsp", "file", "onvif", "webcam"]
CameraStatusLiteral = Literal["active", "inactive", "offline", "error", "maintenance"]
RegionTypeLiteral = Literal[
    "stop_line",
    "zebra_crossing",
    "detection_roi",
    "traffic_signal_roi",
    "lane",
]


class PolygonPoint(BaseModel):
    """Normalized [0.0..1.0] frame coordinate point."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class CameraRegionCreateRequest(BaseModel):
    """Payload to define a stop-line, zebra crossing, or detection ROI on a camera."""

    name: str = Field(min_length=2, max_length=120)
    region_type: RegionTypeLiteral
    polygon_points: List[PolygonPoint] = Field(min_length=2)
    rule_config: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class CameraRegionResponse(BaseModel):
    """Serialized camera detection region."""

    id: uuid.UUID
    camera_id: uuid.UUID
    name: str
    region_type: str
    polygon_points: List[Dict[str, float]]
    rule_config: Dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CameraCreateRequest(BaseModel):
    """Payload to register a CCTV/IP camera or local test video feed."""

    code: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=2, max_length=150)
    location: str = Field(min_length=2, max_length=255)
    city: str = Field(default="Jaipur", min_length=2, max_length=100)
    state: str = Field(default="Rajasthan", min_length=2, max_length=100)
    latitude: Optional[Decimal] = Field(default=None, ge=-90, le=90)
    longitude: Optional[Decimal] = Field(default=None, ge=-180, le=180)
    source_type: CameraSourceLiteral = "rtsp"
    rtsp_url: Optional[str] = Field(default=None, max_length=1024)
    camera_brand: Optional[str] = Field(default=None, max_length=100)
    onvif_host: Optional[str] = Field(default=None, max_length=255)
    onvif_port: Optional[int] = Field(default=None, ge=1, le=65535)
    fps_target: int = Field(default=5, ge=1, le=60)
    resolution_width: int = Field(default=1280, ge=320, le=3840)
    resolution_height: int = Field(default=720, ge=240, le=2160)
    is_active: bool = True


class CameraUpdateRequest(BaseModel):
    """Partial update payload for an existing camera."""

    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    location: Optional[str] = Field(default=None, min_length=2, max_length=255)
    city: Optional[str] = Field(default=None, min_length=2, max_length=100)
    state: Optional[str] = Field(default=None, min_length=2, max_length=100)
    latitude: Optional[Decimal] = Field(default=None, ge=-90, le=90)
    longitude: Optional[Decimal] = Field(default=None, ge=-180, le=180)
    source_type: Optional[CameraSourceLiteral] = None
    rtsp_url: Optional[str] = Field(default=None, max_length=1024)
    camera_brand: Optional[str] = Field(default=None, max_length=100)
    onvif_host: Optional[str] = Field(default=None, max_length=255)
    onvif_port: Optional[int] = Field(default=None, ge=1, le=65535)
    status: Optional[CameraStatusLiteral] = None
    fps_target: Optional[int] = Field(default=None, ge=1, le=60)
    resolution_width: Optional[int] = Field(default=None, ge=320, le=3840)
    resolution_height: Optional[int] = Field(default=None, ge=240, le=2160)
    is_active: Optional[bool] = None


class CameraResponse(BaseModel):
    """Safe camera response never exposing plaintext RTSP credentials."""

    id: uuid.UUID
    code: str
    name: str
    location: str
    city: str
    state: str
    latitude: Optional[Decimal] = None
    longitude: Optional[Decimal] = None
    source_type: str
    has_stream_source: bool
    stream_source_masked: Optional[str] = None
    camera_brand: Optional[str] = None
    onvif_host: Optional[str] = None
    onvif_port: Optional[int] = None
    status: str
    fps_target: int
    resolution_width: int
    resolution_height: int
    last_heartbeat_at: Optional[datetime] = None
    last_error: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CameraDetailResponse(CameraResponse):
    """Camera response including configured detection/crossing regions."""

    regions: List[CameraRegionResponse] = Field(default_factory=list)


class CameraConnectionTestResponse(BaseModel):
    """Result of testing camera stream connectivity."""

    camera_id: uuid.UUID
    reachable: bool
    status: str
    message: str
    stream_metadata: Optional[Dict[str, Any]] = None
    tested_at: datetime


class CameraStatusSummaryResponse(BaseModel):
    """Dashboard overview of camera fleet health."""

    total_cameras: int
    active_cameras: int
    inactive_cameras: int
    offline_cameras: int
    error_cameras: int
    cameras: List[CameraResponse] = Field(default_factory=list)
