"""Audit log and system settings administration endpoints."""

from datetime import datetime, timedelta, timezone
import shutil
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.common import PaginatedResponse
from app.schemas.reports import (
    AuditLogResponse,
    SystemSettingResponse,
    SystemSettingUpdateRequest,
)
from app.services.analytics_and_admin_service import AnalyticsAndAdminService
from app.services.audit_service import AuditService

router = APIRouter(tags=["Audit & Settings"])


class StorageStatsResponse(BaseModel):
    """Disk usage summary for evidence bundles and live vehicle captures."""

    evidence_files: int
    vehicle_capture_files: int
    total_mb: float
    vehicle_captures_mb: float
    retention_days_default: int


class StorageCleanupResponse(BaseModel):
    """Result after pruning expired live vehicle capture photos."""

    deleted_files: int
    reclaimed_mb: float
    retention_days: int


@router.get(
    "/audit-logs",
    response_model=PaginatedResponse[AuditLogResponse],
    summary="View immutable security and officer action audit logs",
)
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    action: Optional[str] = Query(default=None, max_length=100),
    resource_type: Optional[str] = Query(default=None, max_length=64),
    actor_email: Optional[str] = Query(default=None, max_length=255),
    _: User = Depends(require_permissions("audit:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AuditLogResponse]:
    """Return paginated audit log entries filtered by action, resource, or actor."""
    service = AnalyticsAndAdminService(db)
    return await service.list_audit_logs(
        page=page,
        page_size=page_size,
        action=action,
        resource_type=resource_type,
        actor_email=actor_email,
    )


@router.get(
    "/settings",
    response_model=List[SystemSettingResponse],
    summary="List configurable system settings",
)
async def list_settings(
    _: User = Depends(require_permissions("settings:manage")),
    db: AsyncSession = Depends(get_db),
) -> List[SystemSettingResponse]:
    """Return AI thresholds, storage retention, and compliance settings."""
    service = AnalyticsAndAdminService(db)
    return await service.list_settings()


@router.put(
    "/settings/{key}",
    response_model=SystemSettingResponse,
    summary="Update a system setting",
)
async def update_setting(
    key: str,
    payload: SystemSettingUpdateRequest,
    request: Request,
    actor: User = Depends(require_permissions("settings:manage")),
    db: AsyncSession = Depends(get_db),
) -> SystemSettingResponse:
    """Update a configuration key and write an audit log entry."""
    service = AnalyticsAndAdminService(db)
    return await service.update_setting(
        key=key,
        payload=payload,
        actor=actor,
        request=request,
    )


@router.get(
    "/admin/storage/stats",
    response_model=StorageStatsResponse,
    summary="Report evidence and live vehicle photo disk usage",
)
async def get_storage_stats(
    _: User = Depends(require_permissions("settings:manage")),
) -> StorageStatsResponse:
    """Compute exact SSD usage across evidence bundles and vehicle captures."""
    settings = get_settings()
    base = settings.resolved_evidence_path.resolve()
    vehicles_dir = base / "vehicles"

    total_bytes = 0
    ev_files = 0
    veh_bytes = 0
    veh_files = 0

    if base.exists():
        for p in base.rglob("*"):
            if p.is_file():
                sz = p.stat().st_size
                total_bytes += sz
                if vehicles_dir in p.parents:
                    veh_files += 1
                    veh_bytes += sz
                else:
                    ev_files += 1

    return StorageStatsResponse(
        evidence_files=ev_files,
        vehicle_capture_files=veh_files,
        total_mb=round(total_bytes / (1024 * 1024), 2),
        vehicle_captures_mb=round(veh_bytes / (1024 * 1024), 2),
        retention_days_default=settings.EVIDENCE_RETENTION_DAYS,
    )


@router.post(
    "/admin/storage/cleanup",
    response_model=StorageCleanupResponse,
    summary="Prune expired live vehicle capture photos to protect SSD capacity",
)
async def cleanup_old_vehicle_captures(
    retention_days: Optional[int] = Query(default=None, ge=0, le=3650),
    actor: User = Depends(require_permissions("settings:manage")),
    db: AsyncSession = Depends(get_db),
) -> StorageCleanupResponse:
    """Delete live vehicle captures older than retention_days while preserving violation evidence."""
    settings = get_settings()
    days = settings.EVIDENCE_RETENTION_DAYS if retention_days is None else retention_days
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    vehicles_dir = settings.resolved_evidence_path.resolve() / "vehicles"

    deleted = 0
    reclaimed = 0
    if vehicles_dir.exists():
        for p in list(vehicles_dir.rglob("*.jpg")):
            if p.is_file():
                mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
                if mtime <= cutoff or days == 0:
                    reclaimed += p.stat().st_size
                    p.unlink(missing_ok=True)
                    deleted += 1
        for d in sorted(vehicles_dir.iterdir(), reverse=True):
            if d.is_dir() and not any(d.iterdir()):
                shutil.rmtree(d, ignore_errors=True)

    AuditService(db).record(
        action="admin.storage_cleanup",
        resource_type="storage",
        actor_id=actor.id,
        actor_email=actor.email,
        details={"deleted_files": deleted, "reclaimed_bytes": reclaimed, "retention_days": days},
    )
    await db.commit()
    return StorageCleanupResponse(
        deleted_files=deleted,
        reclaimed_mb=round(reclaimed / (1024 * 1024), 2),
        retention_days=days,
    )
