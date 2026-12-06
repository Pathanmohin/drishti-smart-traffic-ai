"""Dashboard analytics, trends, and camera health endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.cameras import CameraStatusSummaryResponse
from app.schemas.reports import DashboardSummaryResponse, DashboardTrendsResponse
from app.services.analytics_and_admin_service import AnalyticsAndAdminService
from app.services.camera_service import CameraService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Get dashboard KPI summary and recent violations",
)
async def get_dashboard_summary(
    _: User = Depends(require_permissions("violations:read")),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return aggregated KPI counters and recent violation list."""
    service = AnalyticsAndAdminService(db)
    return await service.get_dashboard_summary()


@router.get(
    "/trends",
    response_model=DashboardTrendsResponse,
    summary="Get daily violation trends and category breakdown",
)
async def get_dashboard_trends(
    days: int = Query(default=14, ge=1, le=90),
    _: User = Depends(require_permissions("violations:read")),
    db: AsyncSession = Depends(get_db),
) -> DashboardTrendsResponse:
    """Return daily violation series and category counts for dashboard charts."""
    service = AnalyticsAndAdminService(db)
    return await service.get_dashboard_trends(days=days)


@router.get(
    "/camera-status",
    response_model=CameraStatusSummaryResponse,
    summary="Get camera fleet status summary",
)
async def get_camera_status_summary(
    _: User = Depends(require_permissions("cameras:read")),
    db: AsyncSession = Depends(get_db),
) -> CameraStatusSummaryResponse:
    """Return active, inactive, offline, and error counts across all cameras."""
    service = CameraService(db)
    return await service.get_status_summary()
