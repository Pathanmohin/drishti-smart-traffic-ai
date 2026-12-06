"""Dashboard analytics, notifications, CSV/PDF reports, audit logs, and system settings."""

from collections import defaultdict
import csv
from datetime import date, datetime, time, timedelta, timezone
import io
import math
from typing import Dict, List, Optional
import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditLog,
    Camera,
    Notification,
    SystemSetting,
    User,
    Vehicle,
    Violation,
)
from app.repositories.violation_repository import ViolationRepository
from app.schemas.common import PaginatedResponse
from app.schemas.reports import (
    AuditLogResponse,
    DailyTrendPoint,
    DashboardSummaryResponse,
    DashboardTrendsResponse,
    NotificationResponse,
    ReportSummaryResponse,
    SystemSettingResponse,
    SystemSettingUpdateRequest,
)
from app.services.audit_service import AuditService
from app.services.pdf_export import build_simple_pdf_report
from app.services.violation_service import _to_violation_summary


class AnalyticsAndAdminService:
    """Coordinates dashboard KPIs, reports, notifications, audit logs, and settings."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.violation_repo = ViolationRepository(session)
        self.audit = AuditService(session)

    async def get_dashboard_summary(self) -> DashboardSummaryResponse:
        """Return aggregate KPIs across cameras, vehicles, and violations."""
        cameras = (await self.session.execute(select(Camera))).scalars().all()
        total_cameras = len(cameras)
        active_cameras = sum(1 for c in cameras if c.status == "active")
        inactive_cameras = total_cameras - active_cameras

        total_vehicles = int(
            (await self.session.execute(select(func.count(Vehicle.id)))).scalar_one()
        )
        stats = await self.violation_repo.get_statistics()
        recent_rows, _ = await self.violation_repo.list_violations(
            page=1, page_size=10
        )

        return DashboardSummaryResponse(
            total_cameras=total_cameras,
            active_cameras=active_cameras,
            inactive_cameras=inactive_cameras,
            total_vehicles_detected=total_vehicles,
            total_violations=stats["total"],
            pending_reviews=stats["pending"],
            manual_verification_required=stats["manual_verification_required"],
            approved_violations=stats["approved"],
            rejected_violations=stats["rejected"],
            recent_violations=[
                _to_violation_summary(v, cam, veh, pl)
                for v, cam, veh, pl in recent_rows
            ],
        )

    async def get_dashboard_trends(self, days: int = 14) -> DashboardTrendsResponse:
        """Return daily violation counts and category breakdown over the last N days."""
        end_dt = datetime.now(timezone.utc)
        start_dt = end_dt - timedelta(days=days - 1)
        start_date = start_dt.date()

        rows = (
            await self.session.execute(
                select(Violation.detected_at, Violation.violation_type).where(
                    Violation.detected_at
                    >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
                )
            )
        ).all()

        daily_buckets: Dict[date, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        category_totals: Dict[str, int] = defaultdict(int)
        for detected_at, vtype in rows:
            d = detected_at.astimezone(timezone.utc).date()
            daily_buckets[d][vtype] += 1
            category_totals[vtype] += 1

        series: List[DailyTrendPoint] = []
        for offset in range(days):
            cur_date = start_date + timedelta(days=offset)
            counts = dict(daily_buckets.get(cur_date, {}))
            series.append(
                DailyTrendPoint(
                    date=cur_date,
                    total=sum(counts.values()),
                    by_type=counts,
                )
            )

        return DashboardTrendsResponse(
            days=days,
            daily_series=series,
            category_totals=dict(category_totals),
        )

    async def list_notifications(
        self,
        *,
        user_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        unread_only: bool = False,
    ) -> PaginatedResponse[NotificationResponse]:
        """List notifications belonging to the authenticated user."""
        query = select(Notification).where(Notification.user_id == user_id)
        count_query = select(func.count(Notification.id)).where(
            Notification.user_id == user_id
        )
        if unread_only:
            query = query.where(Notification.is_read == False)  # noqa: E712
            count_query = count_query.where(Notification.is_read == False)  # noqa: E712

        total = int((await self.session.execute(count_query)).scalar_one())
        rows = (
            (
                await self.session.execute(
                    query.order_by(Notification.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedResponse(
            items=[
                NotificationResponse(
                    id=n.id,
                    violation_id=n.violation_id,
                    camera_id=n.camera_id,
                    title=n.title,
                    message=n.message,
                    severity=n.severity,
                    is_read=n.is_read,
                    read_at=n.read_at,
                    created_at=n.created_at,
                )
                for n in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=math.ceil(total / page_size) if total > 0 else 0,
        )

    async def mark_notification_read(
        self, *, notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> NotificationResponse:
        """Mark a user's notification as read."""
        notif = (
            await self.session.execute(
                select(Notification).where(
                    Notification.id == notification_id,
                    Notification.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if notif is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notification not found.",
            )
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        await self.session.commit()
        await self.session.refresh(notif)
        return NotificationResponse(
            id=notif.id,
            violation_id=notif.violation_id,
            camera_id=notif.camera_id,
            title=notif.title,
            message=notif.message,
            severity=notif.severity,
            is_read=notif.is_read,
            read_at=notif.read_at,
            created_at=notif.created_at,
        )

    async def build_period_report(
        self,
        *,
        period_label: str,
        date_from: date,
        date_to: date,
    ) -> ReportSummaryResponse:
        """Generate aggregated violation report across a date range."""
        dt_start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        dt_end = datetime.combine(date_to, time.max, tzinfo=timezone.utc)

        rows = (
            await self.session.execute(
                select(Violation, Camera)
                .outerjoin(Camera, Camera.id == Violation.camera_id)
                .where(
                    Violation.detected_at >= dt_start,
                    Violation.detected_at <= dt_end,
                )
            )
        ).all()

        by_type: Dict[str, int] = defaultdict(int)
        by_cam: Dict[str, Dict[str, object]] = {}
        approved = rejected = pending = 0

        for v, cam in rows:
            by_type[v.violation_type] += 1
            if v.review_status == "approved":
                approved += 1
            elif v.review_status == "rejected":
                rejected += 1
            else:
                pending += 1

            cam_key = str(v.camera_id)
            if cam_key not in by_cam:
                by_cam[cam_key] = {
                    "camera_id": cam_key,
                    "camera_name": cam.name if cam else "Unknown",
                    "count": 0,
                }
            by_cam[cam_key]["count"] = int(by_cam[cam_key]["count"]) + 1

        return ReportSummaryResponse(
            period_label=period_label,
            date_from=date_from,
            date_to=date_to,
            total_violations=len(rows),
            approved_count=approved,
            rejected_count=rejected,
            pending_count=pending,
            by_violation_type=dict(by_type),
            by_camera=list(by_cam.values()),
        )

    async def export_violations(
        self,
        *,
        export_format: str,
        actor: User,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        camera_id: Optional[uuid.UUID] = None,
        violation_type: Optional[str] = None,
        request: Optional[Request] = None,
    ) -> tuple[bytes, str, str]:
        """Export filtered violations to CSV or PDF and record an audit log entry."""
        rows, _ = await self.violation_repo.list_violations(
            page=1,
            page_size=2000,
            camera_id=camera_id,
            violation_type=violation_type,
            date_from=date_from,
            date_to=date_to,
        )
        summaries = [_to_violation_summary(v, cam, veh, pl) for v, cam, veh, pl in rows]

        self.audit.record(
            action="report.export",
            resource_type="report",
            actor_id=actor.id,
            actor_email=actor.email,
            details={"format": export_format, "record_count": len(summaries)},
            request=request,
        )
        await self.session.commit()

        fmt = export_format.lower()
        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(
                [
                    "Reference Code",
                    "Detected At (UTC)",
                    "Camera",
                    "Registration Number",
                    "Violation Type",
                    "Confidence",
                    "Review Status",
                    "Challan Status",
                ]
            )
            for s in summaries:
                writer.writerow(
                    [
                        s.reference_code,
                        s.detected_at.isoformat(),
                        s.camera_name or str(s.camera_id),
                        s.registration_number or "PENDING_OCR",
                        s.violation_type,
                        f"{s.confidence:.2f}",
                        s.review_status,
                        s.challan_status,
                    ]
                )
            return buf.getvalue().encode("utf-8"), "text/csv", "violations_report.csv"

        if fmt == "pdf":
            lines = [
                f"Generated By: {actor.full_name} ({actor.email})",
                f"Generated At: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
                f"Total Records: {len(summaries)}",
                "",
                "RefCode | Date(UTC) | Camera | Plate | Type | Status",
                "-" * 78,
            ]
            for s in summaries:
                lines.append(
                    f"{s.reference_code} | {s.detected_at.strftime('%Y-%m-%d %H:%M')} | "
                    f"{(s.camera_name or '-')[:14]} | {s.registration_number or 'UNVERIFIED'} | "
                    f"{s.violation_type} | {s.review_status}"
                )
            pdf_bytes = build_simple_pdf_report(
                "SMART TRAFFIC AI - JAIPUR TRAFFIC VIOLATION REPORT",
                lines,
            )
            return pdf_bytes, "application/pdf", "violations_report.pdf"

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported export format. Use 'csv' or 'pdf'.",
        )

    async def list_audit_logs(
        self,
        *,
        page: int = 1,
        page_size: int = 25,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        actor_email: Optional[str] = None,
    ) -> PaginatedResponse[AuditLogResponse]:
        """List security and officer action audit logs."""
        query = select(AuditLog)
        count_query = select(func.count(AuditLog.id))
        if action:
            query = query.where(AuditLog.action.ilike(f"%{action.strip()}%"))
            count_query = count_query.where(AuditLog.action.ilike(f"%{action.strip()}%"))
        if resource_type:
            query = query.where(AuditLog.resource_type == resource_type.strip())
            count_query = count_query.where(
                AuditLog.resource_type == resource_type.strip()
            )
        if actor_email:
            query = query.where(AuditLog.actor_email.ilike(f"%{actor_email.strip()}%"))
            count_query = count_query.where(
                AuditLog.actor_email.ilike(f"%{actor_email.strip()}%")
            )

        total = int((await self.session.execute(count_query)).scalar_one())
        rows = (
            (
                await self.session.execute(
                    query.order_by(AuditLog.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedResponse(
            items=[
                AuditLogResponse(
                    id=a.id,
                    actor_id=a.actor_id,
                    actor_email=a.actor_email,
                    action=a.action,
                    resource_type=a.resource_type,
                    resource_id=a.resource_id,
                    ip_address=a.ip_address,
                    status=a.status,
                    details=a.details,
                    created_at=a.created_at,
                )
                for a in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=math.ceil(total / page_size) if total > 0 else 0,
        )

    async def list_settings(self) -> List[SystemSettingResponse]:
        """Return configurable system settings, masking sensitive values."""
        rows = (
            (await self.session.execute(select(SystemSetting).order_by(SystemSetting.key)))
            .scalars()
            .all()
        )
        return [
            SystemSettingResponse(
                id=s.id,
                key=s.key,
                value={"masked": True} if s.is_sensitive else s.value,
                category=s.category,
                description=s.description,
                is_sensitive=s.is_sensitive,
                updated_at=s.updated_at,
            )
            for s in rows
        ]

    async def update_setting(
        self,
        *,
        key: str,
        payload: SystemSettingUpdateRequest,
        actor: User,
        request: Optional[Request] = None,
    ) -> SystemSettingResponse:
        """Update a system setting and record an audit trail entry."""
        setting = (
            await self.session.execute(
                select(SystemSetting).where(SystemSetting.key == key)
            )
        ).scalar_one_or_none()
        if setting is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"System setting '{key}' not found.",
            )
        setting.value = payload.value
        if payload.description is not None:
            setting.description = payload.description
        setting.updated_by = actor.id

        self.audit.record(
            action="settings.update",
            resource_type="system_setting",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=key,
            details={"key": key},
            request=request,
        )
        await self.session.commit()
        await self.session.refresh(setting)
        return SystemSettingResponse(
            id=setting.id,
            key=setting.key,
            value={"masked": True} if setting.is_sensitive else setting.value,
            category=setting.category,
            description=setting.description,
            is_sensitive=setting.is_sensitive,
            updated_at=setting.updated_at,
        )
