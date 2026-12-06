"""Authentication endpoints: login, token refresh, logout, and current profile."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import (
    AuthenticatedContext,
    get_authenticated_context,
    get_current_user,
)
from app.database.session import get_db
from app.middleware.rate_limit import login_rate_limiter
from app.models import User
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenPairResponse,
    UserProfileResponse,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService, build_user_profile

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=TokenPairResponse,
    summary="Authenticate officer/admin and issue JWT access & refresh tokens",
)
async def login(
    payload: LoginRequest,
    request: Request,
    _: None = Depends(login_rate_limiter),
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Verify email/password and return signed access + refresh JWT tokens."""
    service = AuthService(db)
    return await service.login(
        email=payload.email,
        password=payload.password,
        request=request,
    )


@router.post(
    "/refresh",
    response_model=TokenPairResponse,
    summary="Rotate refresh token for a new JWT token pair",
)
async def refresh_tokens(
    payload: RefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Exchange a valid unrevoked refresh token for a fresh token pair."""
    service = AuthService(db)
    return await service.refresh_tokens(
        refresh_token=payload.refresh_token,
        request=request,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke current access token and optional refresh token",
)
async def logout(
    payload: LogoutRequest | None = None,
    request: Request = None,  # type: ignore[assignment]
    auth_ctx: AuthenticatedContext = Depends(get_authenticated_context),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Invalidate active tokens so they cannot be reused."""
    service = AuthService(db)
    await service.logout(
        current_user=auth_ctx.user,
        access_payload=auth_ctx.token_payload,
        refresh_token=payload.refresh_token if payload else None,
        request=request,
    )
    return MessageResponse(message="Logged out successfully.")


@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="Get authenticated officer profile, roles, and permissions",
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserProfileResponse:
    """Return the authenticated user's profile and RBAC capabilities."""
    return build_user_profile(current_user)
