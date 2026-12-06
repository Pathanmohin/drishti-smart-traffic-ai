"""User and role management schemas."""

from datetime import datetime
from typing import List, Optional
import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator


class RoleSummaryResponse(BaseModel):
    """Role details with permission codes."""

    id: uuid.UUID
    name: str
    display_name: str
    description: Optional[str] = None
    permissions: List[str] = Field(default_factory=list)


class UserCreateRequest(BaseModel):
    """Payload to create a new authorized officer or administrator."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    badge_number: Optional[str] = Field(default=None, max_length=64)
    phone: Optional[str] = Field(default=None, max_length=20)
    designation: Optional[str] = Field(default=None, max_length=100)
    department_unit: Optional[str] = Field(
        default="Jaipur Traffic Police", max_length=150
    )
    role_names: List[str] = Field(min_length=1)
    is_active: bool = True

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, value: str) -> str:
        """Require basic complexity for officer and admin accounts."""
        has_upper = any(ch.isupper() for ch in value)
        has_lower = any(ch.islower() for ch in value)
        has_digit = any(ch.isdigit() for ch in value)
        if not (has_upper and has_lower and has_digit):
            raise ValueError(
                "Password must contain at least one uppercase letter, lowercase letter, and digit."
            )
        return value


class UserUpdateRequest(BaseModel):
    """Payload to update officer details, active status, or roles."""

    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    badge_number: Optional[str] = Field(default=None, max_length=64)
    phone: Optional[str] = Field(default=None, max_length=20)
    designation: Optional[str] = Field(default=None, max_length=100)
    department_unit: Optional[str] = Field(default=None, max_length=150)
    is_active: Optional[bool] = None
    role_names: Optional[List[str]] = Field(default=None, min_length=1)


class UserSummaryResponse(BaseModel):
    """Safe user representation without password hashes."""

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
    last_login_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
