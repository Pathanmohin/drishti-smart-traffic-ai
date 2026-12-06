"""Daily, monthly, and CSV/PDF export report endpoints."""

from calendar import monthrange
from datetime import date, datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.reports import ReportSummaryResponse
from app.services.analytics_and_admin_service import AnalyticsAndAdminService

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get(
    "/daily",
    response_model=ReportSummaryResponse,
    summary="Get daily traffic violation summary report",
)
async def get_daily_report(
    report_date: Optional[date] = Query(default=None),
    _: User = Depends(require_permissions("reports:read")),
    db: AsyncSession = Depends(get_db),
) -> ReportSummaryResponse:
    """Return violation summary for a single date (defaults to today UTC)."""
    target = report_date or datetime.now(timezone.utc).date()
    service = AnalyticsAndAdminService(db)
    return await service.build_period_report(
        period_label=f"Daily Report ({target.isoformat()})",
        date_from=target,
        date_to=target,
    )


@router.get(
    "/monthly",
    response_model=ReportSummaryResponse,
    summary="Get monthly traffic violation summary report",
)
async def get_monthly_report(
    year: Optional[int] = Query(default=None, ge=2024, le=2100),
    month: Optional[int] = Query(default=None, ge=1, le=12),
    _: User = Depends(require_permissions("reports:read")),
    db: AsyncSession = Depends(get_db),
) -> ReportSummaryResponse:
    """Return violation summary for a calendar month."""
    now = datetime.now(timezone.utc).date()
    y = year or now.year
    m = month or now.month
    last_day = monthrange(y, m)[1]
    service = AnalyticsAndAdminService(db)
    return await service.build_period_report(
        period_label=f"Monthly Report ({y:04d}-{m:02d})",
        date_from=date(y, m, 1),
        date_to=date(y, m, last_day),
    )


@router.get(
    "/export",
    summary="Export filtered violation reports to CSV or PDF",
)
async def export_violations_report(
    request: Request,
    export_format: str = Query(default="csv", alias="format", pattern="^(csv|pdf)$"),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    camera_id: Optional[uuid.UUID] = Query(default=None),
    violation_type: Optional[str] = Query(default=None, max_length=64),
    actor: User = Depends(require_permissions("reports:export")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Generate and download an audited CSV or PDF report."""
    service = AnalyticsAndAdminService(db)
    content, media_type, filename = await service.export_violations(
        export_format=export_format,
        actor=actor,
        date_from=date_from,
        date_to=date_to,
        camera_id=camera_id,
        violation_type=violation_type,
        request=request,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
