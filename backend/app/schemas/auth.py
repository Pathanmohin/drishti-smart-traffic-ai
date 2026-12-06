"""Authentication request and response schemas."""

from datetime import datetime
from typing import List, Optional
import uuid

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Credentials payload for user authentication."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Refresh token rotation request."""

    refresh_token: str = Field(min_length=10)


class LogoutRequest(BaseModel):
    """Optional refresh token to revoke alongside the current access token."""

    refresh_token: Optional[str] = Field(default=None, min_length=10)


class UserProfileResponse(BaseModel):
    """Authenticated user profile with assigned roles and permissions."""

    id: uuid.UUID
    email: EmailStr
    badge_number: Optional[str] = None
    full_name: str
    phone: Optional[str] = None
    designation: Optional[str] = None
    department_unit: Optional[str] = None
    is_active: bool
    is_superuser: bool
    roles: List[str] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list)
    last_login_at: Optional[datetime] = None
    created_at: datetime


class TokenPairResponse(BaseModel):
    """JWT access and refresh token pair returned on login/refresh."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserProfileResponse
