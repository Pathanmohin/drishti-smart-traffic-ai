"""Camera management, ROI region configuration, and health monitoring service."""

from datetime import datetime, timezone
import math
from typing import Awaitable, Callable, List, Optional
import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_sensitive_value, encrypt_sensitive_value
from app.models import Camera, CameraRegion, OfficerAction, User
from app.repositories.camera_repository import CameraRepository
from app.schemas.cameras import (
    CameraConnectionTestResponse,
    CameraCreateRequest,
    CameraDetailResponse,
    CameraRegionCreateRequest,
    CameraRegionResponse,
    CameraResponse,
    CameraStatusSummaryResponse,
    CameraUpdateRequest,
)
from app.schemas.common import PaginatedResponse
from app.services.audit_service import AuditService
from app.services.camera_probe import (
    StreamProbeResult,
    mask_stream_url,
    probe_camera_stream,
)

StreamProbeFn = Callable[[str, str, float], Awaitable[StreamProbeResult]]


def _masked_source_for_camera(camera: Camera) -> Optional[str]:
    if not camera.rtsp_url_encrypted:
        return None
    try:
        plain = decrypt_sensitive_value(camera.rtsp_url_encrypted)
        return mask_stream_url(plain)
    except ValueError:
        return "***encrypted***"


def _to_camera_response(camera: Camera) -> CameraResponse:
    return CameraResponse(
        id=camera.id,
        code=camera.code,
        name=camera.name,
        location=camera.location,
        city=camera.city,
        state=camera.state,
        latitude=camera.latitude,
        longitude=camera.longitude,
        source_type=camera.source_type,
        has_stream_source=bool(camera.rtsp_url_encrypted),
        stream_source_masked=_masked_source_for_camera(camera),
        camera_brand=camera.camera_brand,
        onvif_host=camera.onvif_host,
        onvif_port=camera.onvif_port,
        status=camera.status,
        fps_target=camera.fps_target,
        resolution_width=camera.resolution_width,
        resolution_height=camera.resolution_height,
        last_heartbeat_at=camera.last_heartbeat_at,
        last_error=camera.last_error,
        is_active=camera.is_active,
        created_at=camera.created_at,
        updated_at=camera.updated_at,
    )


def _to_region_response(region: CameraRegion) -> CameraRegionResponse:
    return CameraRegionResponse(
        id=region.id,
        camera_id=region.camera_id,
        name=region.name,
        region_type=region.region_type,
        polygon_points=region.polygon_points,
        rule_config=region.rule_config,
        is_active=region.is_active,
        created_at=region.created_at,
        updated_at=region.updated_at,
    )


class CameraService:
    """Coordinates camera lifecycle, encrypted stream URLs, regions, and diagnostics."""

    def __init__(
        self,
        session: AsyncSession,
        probe_fn: StreamProbeFn = probe_camera_stream,
    ) -> None:
        self.session = session
        self.repo = CameraRepository(session)
        self.audit = AuditService(session)
        self.probe_fn = probe_fn

    async def list_cameras(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        status_filter: Optional[str] = None,
        city: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> PaginatedResponse[CameraResponse]:
        """Return paginated camera records with masked stream URLs."""
        cameras, total = await self.repo.list_cameras(
            page=page,
            page_size=page_size,
            search=search,
            status=status_filter,
            city=city,
            is_active=is_active,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return PaginatedResponse(
            items=[_to_camera_response(cam) for cam in cameras],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_camera(self, camera_id: uuid.UUID) -> CameraDetailResponse:
        """Return camera details and configured detection regions."""
        camera = await self.repo.get_by_id(camera_id, include_regions=True)
        if camera is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera not found.",
            )
        base = _to_camera_response(camera)
        return CameraDetailResponse(
            **base.model_dump(),
            regions=[_to_region_response(r) for r in camera.regions],
        )

    async def create_camera(
        self,
        *,
        payload: CameraCreateRequest,
        actor: User,
        request: Optional[Request] = None,
    ) -> CameraResponse:
        """Register a new camera with encrypted RTSP URL at rest."""
        normalized_code = payload.code.strip().upper()
        if await self.repo.get_by_code(normalized_code) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Camera code '{normalized_code}' already exists.",
            )

        encrypted_source = (
            encrypt_sensitive_value(payload.rtsp_url.strip())
            if payload.rtsp_url and payload.rtsp_url.strip()
            else None
        )

        camera = Camera(
            code=normalized_code,
            name=payload.name.strip(),
            location=payload.location.strip(),
            city=payload.city.strip(),
            state=payload.state.strip(),
            latitude=payload.latitude,
            longitude=payload.longitude,
            source_type=payload.source_type,
            rtsp_url_encrypted=encrypted_source,
            camera_brand=payload.camera_brand.strip() if payload.camera_brand else None,
            onvif_host=payload.onvif_host.strip() if payload.onvif_host else None,
            onvif_port=payload.onvif_port,
            status="inactive",
            fps_target=payload.fps_target,
            resolution_width=payload.resolution_width,
            resolution_height=payload.resolution_height,
            is_active=payload.is_active,
        )
        self.session.add(camera)
        await self.session.flush()

        self.audit.record(
            action="camera.create",
            resource_type="camera",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(camera.id),
            details={"code": camera.code, "city": camera.city},
            request=request,
        )
        await self.session.commit()
        await self.session.refresh(camera)
        return _to_camera_response(camera)

    async def update_camera(
        self,
        *,
        camera_id: uuid.UUID,
        payload: CameraUpdateRequest,
        actor: User,
        request: Optional[Request] = None,
    ) -> CameraResponse:
        """Update camera metadata, stream URL, or status."""
        camera = await self.repo.get_by_id(camera_id)
        if camera is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera not found.",
            )

        update_data = payload.model_dump(exclude_unset=True)
        if "rtsp_url" in update_data:
            raw_url = update_data.pop("rtsp_url")
            camera.rtsp_url_encrypted = (
                encrypt_sensitive_value(raw_url.strip())
                if raw_url and raw_url.strip()
                else None
            )

        for field_name, value in update_data.items():
            if isinstance(value, str):
                value = value.strip()
            setattr(camera, field_name, value)

        self.audit.record(
            action="camera.update",
            resource_type="camera",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(camera.id),
            details={
                "updated_fields": list(payload.model_dump(exclude_unset=True).keys())
            },
            request=request,
        )
        await self.session.commit()
        await self.session.refresh(camera)
        return _to_camera_response(camera)

    async def deactivate_camera(
        self,
        *,
        camera_id: uuid.UUID,
        actor: User,
        request: Optional[Request] = None,
    ) -> CameraResponse:
        """Soft-deactivate a camera to preserve violation and evidence foreign keys."""
        camera = await self.repo.get_by_id(camera_id)
        if camera is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera not found.",
            )

        camera.is_active = False
        camera.status = "inactive"
        self.audit.record(
            action="camera.deactivate",
            resource_type="camera",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(camera.id),
            details={"code": camera.code},
            request=request,
        )
        await self.session.commit()
        await self.session.refresh(camera)
        return _to_camera_response(camera)

    async def test_connection(
        self,
        *,
        camera_id: uuid.UUID,
        actor: User,
        request: Optional[Request] = None,
    ) -> CameraConnectionTestResponse:
        """Decrypt stream URL internally, verify frame read, and update health status."""
        camera = await self.repo.get_by_id(camera_id)
        if camera is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera not found.",
            )

        source = ""
        if camera.rtsp_url_encrypted:
            source = decrypt_sensitive_value(camera.rtsp_url_encrypted)

        probe_result = await self.probe_fn(source, camera.source_type, 5.0)
        now = datetime.now(timezone.utc)

        if probe_result.reachable:
            camera.status = "active"
            camera.last_heartbeat_at = now
            camera.last_error = None
        else:
            camera.status = "error" if source else "offline"
            camera.last_error = probe_result.message[:500]

        self.session.add(
            OfficerAction(
                officer_id=actor.id,
                camera_id=camera.id,
                action_type="camera_connection_tested",
                details={
                    "reachable": probe_result.reachable,
                    "status": camera.status,
                },
            )
        )
        self.audit.record(
            action="camera.test_connection",
            resource_type="camera",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(camera.id),
            status="success" if probe_result.reachable else "failure",
            details={"reachable": probe_result.reachable},
            request=request,
        )
        await self.session.commit()

        return CameraConnectionTestResponse(
            camera_id=camera.id,
            reachable=probe_result.reachable,
            status=camera.status,
            message=probe_result.message,
            stream_metadata=probe_result.metadata,
            tested_at=now,
        )

    async def list_regions(self, camera_id: uuid.UUID) -> List[CameraRegionResponse]:
        """List configured detection regions for a camera."""
        if await self.repo.get_by_id(camera_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera not found.",
            )
        regions = await self.repo.list_regions(camera_id)
        return [_to_region_response(r) for r in regions]

    async def add_region(
        self,
        *,
        camera_id: uuid.UUID,
        payload: CameraRegionCreateRequest,
        actor: User,
        request: Optional[Request] = None,
    ) -> CameraRegionResponse:
        """Add a stop-line, zebra-crossing, or detection ROI to a camera."""
        if await self.repo.get_by_id(camera_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera not found.",
            )

        region = CameraRegion(
            camera_id=camera_id,
            name=payload.name.strip(),
            region_type=payload.region_type,
            polygon_points=[p.model_dump() for p in payload.polygon_points],
            rule_config=payload.rule_config,
            is_active=payload.is_active,
        )
        self.session.add(region)
        await self.session.flush()

        self.audit.record(
            action="camera.region_create",
            resource_type="camera_region",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(region.id),
            details={"camera_id": str(camera_id), "region_type": region.region_type},
            request=request,
        )
        await self.session.commit()
        await self.session.refresh(region)
        return _to_region_response(region)

    async def delete_region(
        self,
        *,
        camera_id: uuid.UUID,
        region_id: uuid.UUID,
        actor: User,
        request: Optional[Request] = None,
    ) -> None:
        """Delete a configured camera region."""
        region = await self.repo.get_region(camera_id, region_id)
        if region is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera region not found.",
            )
        await self.session.delete(region)
        self.audit.record(
            action="camera.region_delete",
            resource_type="camera_region",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(region_id),
            details={"camera_id": str(camera_id)},
            request=request,
        )
        await self.session.commit()

    async def get_status_summary(self) -> CameraStatusSummaryResponse:
        """Return aggregated camera health counts and fleet list."""
        cameras = await self.repo.list_all_for_status()
        responses = [_to_camera_response(c) for c in cameras]
        return CameraStatusSummaryResponse(
            total_cameras=len(cameras),
            active_cameras=sum(1 for c in cameras if c.status == "active"),
            inactive_cameras=sum(1 for c in cameras if c.status == "inactive"),
            offline_cameras=sum(1 for c in cameras if c.status == "offline"),
            error_cameras=sum(1 for c in cameras if c.status == "error"),
            cameras=responses,
        )
