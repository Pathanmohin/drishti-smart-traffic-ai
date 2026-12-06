"""User and role management service."""

import math
from typing import List, Optional
import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import User, UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.common import PaginatedResponse
from app.schemas.users import (
    RoleSummaryResponse,
    UserCreateRequest,
    UserSummaryResponse,
    UserUpdateRequest,
)
from app.services.audit_service import AuditService
from app.services.auth_service import extract_roles_and_permissions


def _to_user_summary(user: User) -> UserSummaryResponse:
    roles, _ = extract_roles_and_permissions(user)
    return UserSummaryResponse(
        id=user.id,
        email=user.email,
        badge_number=user.badge_number,
        full_name=user.full_name,
        phone=user.phone,
        designation=user.designation,
        department_unit=user.department_unit,
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        roles=roles,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


class UserService:
    """Business logic for managing officers, supervisors, and administrators."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = UserRepository(session)
        self.audit = AuditService(session)

    async def list_users(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        role_name: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> PaginatedResponse[UserSummaryResponse]:
        """Return paginated users matching optional filters."""
        users, total = await self.repo.list_users(
            page=page,
            page_size=page_size,
            search=search,
            role_name=role_name,
            is_active=is_active,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return PaginatedResponse(
            items=[_to_user_summary(u) for u in users],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_user(self, user_id: uuid.UUID) -> UserSummaryResponse:
        """Fetch a single user by UUID or raise 404."""
        user = await self.repo.get_by_id(user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )
        return _to_user_summary(user)

    async def create_user(
        self,
        *,
        payload: UserCreateRequest,
        actor: User,
        request: Optional[Request] = None,
    ) -> UserSummaryResponse:
        """Create a new user account and assign requested RBAC roles."""
        normalized_email = payload.email.strip().lower()
        if await self.repo.get_by_email(normalized_email) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email already exists.",
            )

        if payload.badge_number:
            if await self.repo.get_by_badge_number(payload.badge_number) is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A user with this badge number already exists.",
                )

        requested_role_names = sorted(set(payload.role_names))
        roles = await self.repo.get_roles_by_names(requested_role_names)
        if len(roles) != len(requested_role_names):
            found = {r.name for r in roles}
            missing = sorted(set(requested_role_names) - found)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown role(s): {', '.join(missing)}",
            )

        user = User(
            email=normalized_email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name.strip(),
            badge_number=payload.badge_number.strip() if payload.badge_number else None,
            phone=payload.phone.strip() if payload.phone else None,
            designation=payload.designation.strip() if payload.designation else None,
            department_unit=(
                payload.department_unit.strip() if payload.department_unit else None
            ),
            is_active=payload.is_active,
            is_superuser=False,
        )
        self.session.add(user)
        await self.session.flush()

        for role in roles:
            self.session.add(
                UserRole(
                    user_id=user.id,
                    role_id=role.id,
                    assigned_by=actor.id,
                )
            )

        self.audit.record(
            action="user.create",
            resource_type="user",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(user.id),
            details={"email": user.email, "roles": requested_role_names},
            request=request,
        )
        await self.session.commit()

        created = await self.repo.get_by_id(user.id)
        assert created is not None
        return _to_user_summary(created)

    async def update_user(
        self,
        *,
        user_id: uuid.UUID,
        payload: UserUpdateRequest,
        actor: User,
        request: Optional[Request] = None,
    ) -> UserSummaryResponse:
        """Update user profile fields, status, or role assignments."""
        user = await self.repo.get_by_id(user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        if payload.badge_number is not None and payload.badge_number != user.badge_number:
            existing_badge = await self.repo.get_by_badge_number(payload.badge_number)
            if existing_badge is not None and existing_badge.id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Another user already holds this badge number.",
                )
            user.badge_number = payload.badge_number.strip() or None

        if payload.full_name is not None:
            user.full_name = payload.full_name.strip()
        if payload.phone is not None:
            user.phone = payload.phone.strip() or None
        if payload.designation is not None:
            user.designation = payload.designation.strip() or None
        if payload.department_unit is not None:
            user.department_unit = payload.department_unit.strip() or None
        if payload.is_active is not None:
            if user.id == actor.id and payload.is_active is False:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Administrators cannot deactivate their own active session.",
                )
            user.is_active = payload.is_active

        if payload.role_names is not None:
            requested_role_names = sorted(set(payload.role_names))
            roles = await self.repo.get_roles_by_names(requested_role_names)
            if len(roles) != len(requested_role_names):
                found = {r.name for r in roles}
                missing = sorted(set(requested_role_names) - found)
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unknown role(s): {', '.join(missing)}",
                )
            user.user_roles.clear()
            await self.session.flush()
            for role in roles:
                user.user_roles.append(
                    UserRole(
                        user_id=user.id,
                        role_id=role.id,
                        assigned_by=actor.id,
                    )
                )

        self.audit.record(
            action="user.update",
            resource_type="user",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(user.id),
            details={"updated_fields": list(payload.model_dump(exclude_unset=True).keys())},
            request=request,
        )
        await self.session.commit()

        updated = await self.repo.get_by_id(user.id)
        assert updated is not None
        return _to_user_summary(updated)

    async def list_roles(self) -> List[RoleSummaryResponse]:
        """List all available RBAC roles and their permissions."""
        roles = await self.repo.list_all_roles()
        return [
            RoleSummaryResponse(
                id=role.id,
                name=role.name,
                display_name=role.display_name,
                description=role.description,
                permissions=sorted(p.code for p in role.permissions),
            )
            for role in roles
        ]
