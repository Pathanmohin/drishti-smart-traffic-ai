"""User and RBAC role management endpoints."""

from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.common import PaginatedResponse
from app.schemas.users import (
    RoleSummaryResponse,
    UserCreateRequest,
    UserSummaryResponse,
    UserUpdateRequest,
)
from app.services.user_service import UserService

router = APIRouter(tags=["Users & Roles"])


@router.get(
    "/users",
    response_model=PaginatedResponse[UserSummaryResponse],
    summary="List officers and administrators with pagination and filtering",
)
async def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: Optional[str] = Query(default=None, max_length=100),
    role: Optional[str] = Query(default=None, max_length=64),
    is_active: Optional[bool] = Query(default=None),
    _: User = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[UserSummaryResponse]:
    """Return paginated users filtered by search string, role, or active flag."""
    service = UserService(db)
    return await service.list_users(
        page=page,
        page_size=page_size,
        search=search,
        role_name=role,
        is_active=is_active,
    )


@router.post(
    "/users",
    response_model=UserSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new officer or admin user",
)
async def create_user(
    payload: UserCreateRequest,
    request: Request,
    actor: User = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
) -> UserSummaryResponse:
    """Register a new authorized user and assign initial roles."""
    service = UserService(db)
    return await service.create_user(payload=payload, actor=actor, request=request)


@router.get(
    "/users/{user_id}",
    response_model=UserSummaryResponse,
    summary="Get user details by ID",
)
async def get_user(
    user_id: uuid.UUID,
    _: User = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
) -> UserSummaryResponse:
    """Fetch a single user account."""
    service = UserService(db)
    return await service.get_user(user_id)


@router.put(
    "/users/{user_id}",
    response_model=UserSummaryResponse,
    summary="Update user profile, active status, or role assignments",
)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    request: Request,
    actor: User = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
) -> UserSummaryResponse:
    """Update user metadata or roles with audit trail recording."""
    service = UserService(db)
    return await service.update_user(
        user_id=user_id,
        payload=payload,
        actor=actor,
        request=request,
    )


@router.get(
    "/roles",
    response_model=List[RoleSummaryResponse],
    summary="List available RBAC roles and permissions",
)
async def list_roles(
    _: User = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
) -> List[RoleSummaryResponse]:
    """Return all configured system roles and their permissions."""
    service = UserService(db)
    return await service.list_roles()
