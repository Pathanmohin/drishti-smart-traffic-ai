"""Repository for user, role, permission, and token revocation persistence."""

from datetime import datetime
from typing import List, Optional, Sequence
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import RevokedToken, Role, User, UserRole


class UserRepository:
    """Data access helpers for users, roles, and revoked tokens."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _base_user_query(self):
        return select(User).options(
            selectinload(User.user_roles)
            .selectinload(UserRole.role)
            .selectinload(Role.permissions)
        )

    async def get_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        """Load a user with roles and permissions by UUID."""
        result = await self.session.execute(
            self._base_user_query().where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> Optional[User]:
        """Load a user with roles and permissions by case-insensitive email."""
        normalized = email.strip().lower()
        result = await self.session.execute(
            self._base_user_query().where(func.lower(User.email) == normalized)
        )
        return result.scalar_one_or_none()

    async def get_by_badge_number(self, badge_number: str) -> Optional[User]:
        """Find a user by badge number."""
        result = await self.session.execute(
            select(User).where(User.badge_number == badge_number)
        )
        return result.scalar_one_or_none()

    async def list_users(
        self,
        *,
        page: int,
        page_size: int,
        search: Optional[str] = None,
        role_name: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> tuple[List[User], int]:
        """Return paginated users filtered by search term, role, and active status."""
        query = self._base_user_query()
        count_query = select(func.count(func.distinct(User.id))).select_from(User)

        if search:
            pattern = f"%{search.strip()}%"
            filter_expr = or_(
                User.email.ilike(pattern),
                User.full_name.ilike(pattern),
                User.badge_number.ilike(pattern),
            )
            query = query.where(filter_expr)
            count_query = count_query.where(filter_expr)

        if is_active is not None:
            query = query.where(User.is_active == is_active)
            count_query = count_query.where(User.is_active == is_active)

        if role_name:
            query = query.join(UserRole, UserRole.user_id == User.id).join(
                Role, Role.id == UserRole.role_id
            ).where(Role.name == role_name)
            count_query = count_query.join(UserRole, UserRole.user_id == User.id).join(
                Role, Role.id == UserRole.role_id
            ).where(Role.name == role_name)

        total = int((await self.session.execute(count_query)).scalar_one())
        offset = (page - 1) * page_size
        rows = (
            (
                await self.session.execute(
                    query.order_by(User.created_at.desc()).offset(offset).limit(page_size)
                )
            )
            .scalars()
            .unique()
            .all()
        )
        return list(rows), total

    async def get_roles_by_names(self, role_names: Sequence[str]) -> List[Role]:
        """Fetch Role rows matching given role names."""
        result = await self.session.execute(
            select(Role)
            .options(selectinload(Role.permissions))
            .where(Role.name.in_(list(role_names)))
        )
        return list(result.scalars().all())

    async def list_all_roles(self) -> List[Role]:
        """Return all RBAC roles with their permissions."""
        result = await self.session.execute(
            select(Role)
            .options(selectinload(Role.permissions))
            .order_by(Role.name.asc())
        )
        return list(result.scalars().all())

    async def is_token_revoked(self, jti: str) -> bool:
        """Check whether a JWT JTI has been revoked."""
        result = await self.session.execute(
            select(RevokedToken.id).where(RevokedToken.jti == jti)
        )
        return result.scalar_one_or_none() is not None

    async def revoke_token(
        self,
        *,
        jti: str,
        token_type: str,
        user_id: Optional[uuid.UUID],
        expires_at: datetime,
    ) -> None:
        """Persist a revoked JWT JTI idempotently."""
        if await self.is_token_revoked(jti):
            return
        self.session.add(
            RevokedToken(
                jti=jti,
                token_type=token_type,
                user_id=user_id,
                expires_at=expires_at,
            )
        )
