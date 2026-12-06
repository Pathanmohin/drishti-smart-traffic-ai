"""FastAPI dependencies for JWT authentication and RBAC permission checks."""

from dataclasses import dataclass
from typing import Any, Callable, Dict
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_jwt_token
from app.database.session import get_db
from app.models import User
from app.repositories.user_repository import UserRepository
from app.services.auth_service import extract_roles_and_permissions

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedContext:
    """Holds the authenticated User ORM object and decoded JWT claims."""

    user: User
    token_payload: Dict[str, Any]


async def get_authenticated_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedContext:
    """Validate Bearer JWT access token, revocation status, and active user record."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_jwt_token(credentials.credentials, expected_type="access")
        user_id = uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    repo = UserRepository(db)
    if await repo.is_token_revoked(str(payload["jti"])):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await repo.get_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthenticatedContext(user=user, token_payload=payload)


async def get_current_user(
    auth_ctx: AuthenticatedContext = Depends(get_authenticated_context),
) -> User:
    """Return the authenticated active User."""
    return auth_ctx.user


def require_permissions(*required_permissions: str) -> Callable[..., User]:
    """Return a dependency enforcing that the user has all required permissions."""

    async def _permission_dependency(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if current_user.is_superuser:
            return current_user

        _, user_permissions = extract_roles_and_permissions(current_user)
        missing = [perm for perm in required_permissions if perm not in user_permissions]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission(s): {', '.join(missing)}",
            )
        return current_user

    return _permission_dependency
