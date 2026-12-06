"""User notification feed endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import get_current_user, require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.common import PaginatedResponse
from app.schemas.reports import NotificationResponse
from app.services.analytics_and_admin_service import AnalyticsAndAdminService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "",
    response_model=PaginatedResponse[NotificationResponse],
    summary="List notifications for the authenticated user",
)
async def list_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    unread_only: bool = Query(default=False),
    current_user: User = Depends(require_permissions("notifications:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[NotificationResponse]:
    """Return paginated violation and system notifications."""
    service = AnalyticsAndAdminService(db)
    return await service.list_notifications(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        unread_only=unread_only,
    )


@router.post(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    summary="Mark a notification as read",
)
async def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationResponse:
    """Acknowledge a notification."""
    service = AnalyticsAndAdminService(db)
    return await service.mark_notification_read(
        notification_id=notification_id,
        user_id=current_user.id,
    )
