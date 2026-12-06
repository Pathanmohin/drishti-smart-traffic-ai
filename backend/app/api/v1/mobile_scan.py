"""Mobile camera live frame scanning and live feed relay endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.mobile_scan import (
    LiveScanFeedItem,
    MobileFrameScanResponse,
    ScannedVehicleDetection,
    VideoAnalyzeResponse,
)
from app.schemas.violations import ViolationDetailResponse
from app.services.live_stream_relay import live_stream_relay
from app.services.mobile_scan_service import MobileScanService

router = APIRouter(prefix="/mobile-scan", tags=["Mobile Scanner"])


@router.post(
    "/frame",
    response_model=MobileFrameScanResponse,
    summary="Analyze a JPEG frame captured from the officer's mobile camera",
)
async def scan_mobile_frame(
    file: UploadFile = File(...),
    camera_code: str = Form(default="JPR-MOBILE-001", max_length=64),
    save_records: bool = Form(default=True),
    latitude: Optional[float] = Form(default=None),
    longitude: Optional[float] = Form(default=None),
    location_label: Optional[str] = Form(default=None, max_length=200),
    cooldown_seconds: Optional[int] = Form(default=None, ge=0, le=3600),
    actor: User = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
) -> MobileFrameScanResponse:
    """Run AI vehicle detection, ANPR, triple-riding & watchlist check on a mobile frame."""
    image_bytes = await file.read()
    service = MobileScanService(db)
    return await service.scan_frame(
        image_bytes=image_bytes,
        camera_code=camera_code,
        save_records=save_records,
        actor=actor,
        latitude=latitude,
        longitude=longitude,
        location_label=location_label,
        cooldown_seconds=cooldown_seconds,
    )


@router.post(
    "/flag-violation",
    response_model=ViolationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Manually flag a traffic violation with camera photo from mobile scanner",
)
async def flag_mobile_violation(
    file: UploadFile = File(...),
    violation_type: str = Form(..., min_length=2, max_length=64),
    camera_code: str = Form(default="JPR-MOBILE-001", max_length=64),
    registration_number: Optional[str] = Form(default=None, max_length=32),
    vehicle_type: str = Form(default="other", max_length=32),
    latitude: Optional[float] = Form(default=None),
    longitude: Optional[float] = Form(default=None),
    location_label: Optional[str] = Form(default=None, max_length=200),
    notes: Optional[str] = Form(default=None, max_length=500),
    actor: User = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
) -> ViolationDetailResponse:
    """Create a pending violation + SHA-256 evidence bundle from field officer phone capture."""
    image_bytes = await file.read()
    service = MobileScanService(db)
    return await service.flag_violation(
        image_bytes=image_bytes,
        violation_type=violation_type,
        camera_code=camera_code,
        actor=actor,
        registration_number=registration_number,
        vehicle_type=vehicle_type,
        latitude=latitude,
        longitude=longitude,
        location_label=location_label,
        notes=notes,
    )


@router.post(
    "/analyze-video",
    response_model=VideoAnalyzeResponse,
    summary="Analyze an uploaded MP4/MOV traffic clip for vehicles, plates, and violations",
)
async def analyze_traffic_video(
    file: UploadFile = File(...),
    camera_code: str = Form(default="JPR-VIDEO-001", max_length=64),
    save_records: bool = Form(default=True),
    actor: User = Depends(require_permissions("cameras:read")),
    db: AsyncSession = Depends(get_db),
) -> VideoAnalyzeResponse:
    """Sample frames (~1 FPS up to 45 frames) from an uploaded video clip."""
    video_bytes = await file.read()
    service = MobileScanService(db)
    return await service.analyze_video(
        video_bytes=video_bytes,
        filename=file.filename or "traffic_clip.mp4",
        camera_code=camera_code,
        save_records=save_records,
        actor=actor,
    )


@router.get(
    "/latest",
    response_model=List[LiveScanFeedItem],
    summary="List latest live telemetry from mobile camera scanners",
)
async def list_latest_mobile_scans(
    _: User = Depends(require_permissions("cameras:read")),
) -> List[LiveScanFeedItem]:
    """Return latest frame scan metadata for Web Admin Live Monitoring."""
    snapshots = live_stream_relay.list_all()
    return [
        LiveScanFeedItem(
            camera_id=s.camera_id,
            camera_code=s.camera_code,
            camera_name=s.camera_name,
            vehicle_count=s.vehicle_count,
            inference_device=s.inference_device,
            inference_ms=s.inference_ms,
            detections=[ScannedVehicleDetection(**d) for d in s.detections],
            updated_at=s.updated_at,
        )
        for s in snapshots
    ]
