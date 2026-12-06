"""Schemas for dashboard summary, trends, reports, notifications, audit logs, and settings."""

from datetime import date, datetime
from typing import Any, Dict, List, Optional
import uuid

from pydantic import BaseModel, Field

from app.schemas.violations import ViolationSummaryResponse


class DashboardSummaryResponse(BaseModel):
    """Top-level KPI summary shared by Flutter Mobile and Web Admin."""

    total_cameras: int
    active_cameras: int
    inactive_cameras: int
    total_vehicles_detected: int
    total_violations: int
    pending_reviews: int
    manual_verification_required: int
    approved_violations: int
    rejected_violations: int
    recent_violations: List[ViolationSummaryResponse] = Field(default_factory=list)


class DailyTrendPoint(BaseModel):
    """Daily violation count breakdown for trend charts."""

    date: date
    total: int
    by_type: Dict[str, int] = Field(default_factory=dict)


class DashboardTrendsResponse(BaseModel):
    """Trend series and violation category totals."""

    days: int
    daily_series: List[DailyTrendPoint] = Field(default_factory=list)
    category_totals: Dict[str, int] = Field(default_factory=dict)


class NotificationResponse(BaseModel):
    """Officer/operator alert notification."""

    id: uuid.UUID
    violation_id: Optional[uuid.UUID] = None
    camera_id: Optional[uuid.UUID] = None
    title: str
    message: str
    severity: str
    is_read: bool
    read_at: Optional[datetime] = None
    created_at: datetime


class AuditLogResponse(BaseModel):
    """Immutable audit log entry."""

    id: uuid.UUID
    actor_id: Optional[uuid.UUID] = None
    actor_email: Optional[str] = None
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    ip_address: Optional[str] = None
    status: str
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SystemSettingResponse(BaseModel):
    """System policy or threshold setting."""

    id: uuid.UUID
    key: str
    value: Dict[str, Any]
    category: str
    description: Optional[str] = None
    is_sensitive: bool
    updated_at: datetime


class SystemSettingUpdateRequest(BaseModel):
    """Update payload for an existing system setting."""

    value: Dict[str, Any]
    description: Optional[str] = Field(default=None, max_length=500)


class ReportSummaryResponse(BaseModel):
    """Structured daily or monthly traffic violation report."""

    period_label: str
    date_from: date
    date_to: date
    total_violations: int
    approved_count: int
    rejected_count: int
    pending_count: int
    by_violation_type: Dict[str, int] = Field(default_factory=dict)
    by_camera: List[Dict[str, Any]] = Field(default_factory=list)
