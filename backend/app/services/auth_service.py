"""Authentication service: login, token rotation, logout revocation, and profile."""

from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_jwt_token,
    decode_jwt_token,
    verify_password,
)
from app.models import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import TokenPairResponse, UserProfileResponse
from app.services.audit_service import AuditService


def extract_roles_and_permissions(user: User) -> tuple[list[str], list[str]]:
    """Return sorted role names and permission codes assigned to a user."""
    roles = sorted({ur.role.name for ur in user.user_roles if ur.role is not None})
    permissions = sorted(
        {
            perm.code
            for ur in user.user_roles
            if ur.role is not None
            for perm in ur.role.permissions
        }
    )
    return roles, permissions


def build_user_profile(user: User) -> UserProfileResponse:
    """Serialize a User ORM entity into a safe UserProfileResponse."""
    roles, permissions = extract_roles_and_permissions(user)
    return UserProfileResponse(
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
        permissions=permissions,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


class AuthService:
    """Coordinates credential verification, JWT issuance, rotation, and logout."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.user_repo = UserRepository(session)
        self.audit = AuditService(session)
        self.settings = get_settings()

    def _issue_token_pair(self, user: User) -> TokenPairResponse:
        roles, _ = extract_roles_and_permissions(user)
        access_token, _, _ = create_jwt_token(
            subject=str(user.id),
            token_type="access",
            extra_claims={"roles": roles},
        )
        refresh_token, _, _ = create_jwt_token(
            subject=str(user.id),
            token_type="refresh",
        )
        return TokenPairResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in_seconds=self.settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=build_user_profile(user),
        )

    async def login(
        self,
        *,
        email: str,
        password: str,
        request: Optional[Request] = None,
    ) -> TokenPairResponse:
        """Authenticate user credentials and issue a JWT token pair."""
        normalized_email = email.strip().lower()
        user = await self.user_repo.get_by_email(normalized_email)

        if user is None or not verify_password(password, user.hashed_password):
            self.audit.record(
                action="auth.login",
                resource_type="auth",
                actor_email=normalized_email,
                status="failure",
                details={"reason": "invalid_credentials"},
                request=request,
            )
            await self.session.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if not user.is_active:
            self.audit.record(
                action="auth.login",
                resource_type="auth",
                actor_id=user.id,
                actor_email=user.email,
                resource_id=str(user.id),
                status="failure",
                details={"reason": "inactive_account"},
                request=request,
            )
            await self.session.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated. Contact an administrator.",
            )

        user.last_login_at = datetime.now(timezone.utc)
        self.audit.record(
            action="auth.login",
            resource_type="auth",
            actor_id=user.id,
            actor_email=user.email,
            resource_id=str(user.id),
            status="success",
            request=request,
        )
        await self.session.commit()
        return self._issue_token_pair(user)

    async def refresh_tokens(
        self,
        *,
        refresh_token: str,
        request: Optional[Request] = None,
    ) -> TokenPairResponse:
        """Validate and rotate a refresh token into a new access/refresh pair."""
        try:
            payload = decode_jwt_token(refresh_token, expected_type="refresh")
            user_id = uuid.UUID(str(payload["sub"]))
        except (ValueError, KeyError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token.",
            )

        jti = str(payload["jti"])
        if await self.user_repo.is_token_revoked(jti):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked.",
            )

        user = await self.user_repo.get_by_id(user_id)
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive.",
            )

        exp_ts = int(payload["exp"])
        await self.user_repo.revoke_token(
            jti=jti,
            token_type="refresh",
            user_id=user.id,
            expires_at=datetime.fromtimestamp(exp_ts, tz=timezone.utc),
        )
        self.audit.record(
            action="auth.refresh",
            resource_type="auth",
            actor_id=user.id,
            actor_email=user.email,
            resource_id=str(user.id),
            status="success",
            request=request,
        )
        await self.session.commit()
        return self._issue_token_pair(user)

    async def logout(
        self,
        *,
        current_user: User,
        access_payload: dict,
        refresh_token: Optional[str] = None,
        request: Optional[Request] = None,
    ) -> None:
        """Revoke active access token and optional refresh token."""
        access_jti = str(access_payload["jti"])
        access_exp = datetime.fromtimestamp(int(access_payload["exp"]), tz=timezone.utc)
        await self.user_repo.revoke_token(
            jti=access_jti,
            token_type="access",
            user_id=current_user.id,
            expires_at=access_exp,
        )

        if refresh_token:
            try:
                refresh_payload = decode_jwt_token(refresh_token, expected_type="refresh")
                if str(refresh_payload["sub"]) == str(current_user.id):
                    await self.user_repo.revoke_token(
                        jti=str(refresh_payload["jti"]),
                        token_type="refresh",
                        user_id=current_user.id,
                        expires_at=datetime.fromtimestamp(
                            int(refresh_payload["exp"]), tz=timezone.utc
                        ),
                    )
            except ValueError:
                pass

        self.audit.record(
            action="auth.logout",
            resource_type="auth",
            actor_id=current_user.id,
            actor_email=current_user.email,
            resource_id=str(current_user.id),
            status="success",
            request=request,
        )
        await self.session.commit()
