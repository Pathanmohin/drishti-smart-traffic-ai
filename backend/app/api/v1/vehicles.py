"""Vehicle search, ANPR plate history, and AI detection ingestion endpoints."""

from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.common import PaginatedResponse
from app.schemas.vehicles import (
    VehicleDetailResponse,
    VehicleDetectionIngestRequest,
    VehicleDetectionIngestResponse,
    VehicleResponse,
    VehicleUpdateRequest,
)
from app.services.vehicle_service import VehicleService

router = APIRouter(prefix="/vehicles", tags=["Vehicles & ANPR"])


@router.get(
    "",
    response_model=PaginatedResponse[VehicleResponse],
    summary="List tracked vehicles with pagination and filters",
)
async def list_vehicles(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    vehicle_type: Optional[str] = Query(default=None, max_length=32),
    registration_number: Optional[str] = Query(default=None, max_length=32),
    _: User = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[VehicleResponse]:
    """List known vehicles filtered by type or registration number."""
    service = VehicleService(db)
    return await service.list_vehicles(
        page=page,
        page_size=page_size,
        vehicle_type=vehicle_type,
        registration_number=registration_number,
    )


@router.get(
    "/search",
    response_model=List[VehicleResponse],
    summary="Search vehicles by registration number",
)
async def search_vehicles(
    registration_number: str = Query(..., min_length=2, max_length=32),
    _: User = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
) -> List[VehicleResponse]:
    """Search vehicles matching full or partial Indian registration numbers."""
    service = VehicleService(db)
    return await service.search_by_registration(registration_number)


@router.get(
    "/plates/{plate_id}/photo",
    summary="Serve captured vehicle or plate crop photo for a specific observation",
)
async def get_plate_photo(
    plate_id: uuid.UUID,
    kind: str = Query(default="vehicle", pattern="^(vehicle|plate)$"),
    _: User = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Stream the captured vehicle or plate JPEG recorded for a plate detection."""
    service = VehicleService(db)
    file_path, media_type = await service.resolve_vehicle_photo_file(
        plate_id=plate_id, kind=kind
    )
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/{vehicle_id}/photo",
    summary="Serve the most recent captured photo of a tracked vehicle",
)
async def get_vehicle_photo(
    vehicle_id: uuid.UUID,
    kind: str = Query(default="vehicle", pattern="^(vehicle|plate)$"),
    _: User = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Stream the newest captured JPEG photo associated with a vehicle."""
    service = VehicleService(db)
    file_path, media_type = await service.resolve_vehicle_photo_file(
        vehicle_id=vehicle_id, kind=kind
    )
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/{vehicle_id}",
    response_model=VehicleDetailResponse,
    summary="Get vehicle details and ANPR plate observation history",
)
async def get_vehicle(
    vehicle_id: uuid.UUID,
    _: User = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDetailResponse:
    """Return vehicle metadata and linked ANPR observations."""
    service = VehicleService(db)
    return await service.get_vehicle(vehicle_id)


@router.patch(
    "/{vehicle_id}",
    response_model=VehicleDetailResponse,
    summary="Correct a vehicle's OCR plate or type (merges automatically if target plate exists)",
)
async def update_vehicle(
    vehicle_id: uuid.UUID,
    payload: VehicleUpdateRequest,
    actor: User = Depends(require_permissions("violations:review")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDetailResponse:
    """Manually fix an OCR misread registration plate or merge into an existing vehicle."""
    return await VehicleService(db).update_vehicle(
        vehicle_id=vehicle_id, payload=payload, actor=actor
    )


@router.delete(
    "/{vehicle_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a false-positive vehicle record",
)
async def delete_vehicle(
    vehicle_id: uuid.UUID,
    actor: User = Depends(require_permissions("violations:review")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove an erroneous vehicle record."""
    await VehicleService(db).delete_vehicle(vehicle_id=vehicle_id, actor=actor)


@router.post(
    "/detections",
    response_model=VehicleDetectionIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a tracked vehicle detection and optional ANPR observation",
)
async def ingest_vehicle_detection(
    payload: VehicleDetectionIngestRequest,
    _: User = Depends(require_permissions("cameras:control")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDetectionIngestResponse:
    """Deduplicate by (camera_id, tracking_id) and persist detection + plate."""
    service = VehicleService(db)
    return await service.ingest_detection(payload)
