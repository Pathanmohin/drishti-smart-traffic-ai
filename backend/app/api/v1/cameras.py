"""Camera CRUD, ROI regions, and stream connection testing endpoints."""

from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.cameras import (
    CameraConnectionTestResponse,
    CameraCreateRequest,
    CameraDetailResponse,
    CameraRegionCreateRequest,
    CameraRegionResponse,
    CameraResponse,
    CameraUpdateRequest,
)
from app.schemas.common import MessageResponse, PaginatedResponse
from app.services.camera_service import CameraService
from app.services.live_stream_relay import live_stream_relay

router = APIRouter(prefix="/cameras", tags=["Cameras"])


@router.get(
    "",
    response_model=PaginatedResponse[CameraResponse],
    summary="List registered traffic cameras with pagination and filters",
)
async def list_cameras(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: Optional[str] = Query(default=None, max_length=100),
    status_filter: Optional[str] = Query(default=None, alias="status", max_length=32),
    city: Optional[str] = Query(default=None, max_length=100),
    is_active: Optional[bool] = Query(default=None),
    _: User = Depends(require_permissions("cameras:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[CameraResponse]:
    """Return paginated cameras without exposing RTSP credentials."""
    service = CameraService(db)
    return await service.list_cameras(
        page=page,
        page_size=page_size,
        search=search,
        status_filter=status_filter,
        city=city,
        is_active=is_active,
    )


@router.post(
    "",
    response_model=CameraResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new traffic camera with encrypted RTSP URL",
)
async def create_camera(
    payload: CameraCreateRequest,
    request: Request,
    actor: User = Depends(require_permissions("cameras:write")),
    db: AsyncSession = Depends(get_db),
) -> CameraResponse:
    """Create a camera record storing any RTSP URL encrypted at rest."""
    service = CameraService(db)
    return await service.create_camera(payload=payload, actor=actor, request=request)


@router.get(
    "/{camera_id}",
    response_model=CameraDetailResponse,
    summary="Get camera details and configured detection regions",
)
async def get_camera(
    camera_id: uuid.UUID,
    _: User = Depends(require_permissions("cameras:read")),
    db: AsyncSession = Depends(get_db),
) -> CameraDetailResponse:
    """Fetch a single camera and its ROI regions."""
    service = CameraService(db)
    return await service.get_camera(camera_id)


@router.put(
    "/{camera_id}",
    response_model=CameraResponse,
    summary="Update camera configuration",
)
async def update_camera(
    camera_id: uuid.UUID,
    payload: CameraUpdateRequest,
    request: Request,
    actor: User = Depends(require_permissions("cameras:write")),
    db: AsyncSession = Depends(get_db),
) -> CameraResponse:
    """Update camera settings or replace encrypted RTSP source."""
    service = CameraService(db)
    return await service.update_camera(
        camera_id=camera_id,
        payload=payload,
        actor=actor,
        request=request,
    )


@router.delete(
    "/{camera_id}",
    response_model=CameraResponse,
    summary="Deactivate a camera",
)
async def deactivate_camera(
    camera_id: uuid.UUID,
    request: Request,
    actor: User = Depends(require_permissions("cameras:write")),
    db: AsyncSession = Depends(get_db),
) -> CameraResponse:
    """Soft-deactivate a camera while retaining violation and evidence history."""
    service = CameraService(db)
    return await service.deactivate_camera(
        camera_id=camera_id,
        actor=actor,
        request=request,
    )


@router.post(
    "/{camera_id}/test-connection",
    response_model=CameraConnectionTestResponse,
    summary="Test live camera RTSP or video source connectivity",
)
async def test_camera_connection(
    camera_id: uuid.UUID,
    request: Request,
    actor: User = Depends(require_permissions("cameras:control")),
    db: AsyncSession = Depends(get_db),
) -> CameraConnectionTestResponse:
    """Probe the configured camera source and update heartbeat status."""
    service = CameraService(db)
    return await service.test_connection(
        camera_id=camera_id,
        actor=actor,
        request=request,
    )


@router.get(
    "/{camera_id}/regions",
    response_model=List[CameraRegionResponse],
    summary="List configured detection regions for a camera",
)
async def list_camera_regions(
    camera_id: uuid.UUID,
    _: User = Depends(require_permissions("cameras:read")),
    db: AsyncSession = Depends(get_db),
) -> List[CameraRegionResponse]:
    """Fetch stop-line, zebra-crossing, and signal ROIs for a camera."""
    service = CameraService(db)
    return await service.list_regions(camera_id)


@router.post(
    "/{camera_id}/regions",
    response_model=CameraRegionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a detection or stop-line region to a camera",
)
async def add_camera_region(
    camera_id: uuid.UUID,
    payload: CameraRegionCreateRequest,
    request: Request,
    actor: User = Depends(require_permissions("cameras:write")),
    db: AsyncSession = Depends(get_db),
) -> CameraRegionResponse:
    """Create a normalized polygon or line region for AI rule evaluation."""
    service = CameraService(db)
    return await service.add_region(
        camera_id=camera_id,
        payload=payload,
        actor=actor,
        request=request,
    )


@router.delete(
    "/{camera_id}/regions/{region_id}",
    response_model=MessageResponse,
    summary="Remove a detection region from a camera",
)
async def delete_camera_region(
    camera_id: uuid.UUID,
    region_id: uuid.UUID,
    request: Request,
    actor: User = Depends(require_permissions("cameras:write")),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Delete a configured camera region."""
    service = CameraService(db)
    await service.delete_region(
        camera_id=camera_id,
        region_id=region_id,
        actor=actor,
        request=request,
    )
    return MessageResponse(message="Camera region deleted.")


@router.get(
    "/{camera_id}/live-frame",
    summary="Fetch latest annotated live frame JPEG for a camera or mobile scanner",
)
async def get_camera_live_frame(
    camera_id: uuid.UUID,
    _: User = Depends(require_permissions("cameras:read")),
) -> Response:
    """Return latest in-memory annotated JPEG frame for live monitoring."""
    snapshot = live_stream_relay.get(camera_id)
    if snapshot is None or not snapshot.jpeg_bytes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No live frame available for this camera yet.",
        )
    return Response(
        content=snapshot.jpeg_bytes,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )
