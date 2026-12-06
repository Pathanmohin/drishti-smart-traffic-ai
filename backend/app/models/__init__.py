"""SQLAlchemy ORM model exports for Alembic metadata discovery."""

from app.database.session import Base
from app.models.auth import (
    Permission,
    RevokedToken,
    Role,
    User,
    UserRole,
    role_permissions,
)
from app.models.camera import Camera, CameraRegion
from app.models.system import AuditLog, Notification, SystemSetting
from app.models.vehicle import Vehicle, VehiclePlate
from app.models.violation import (
    Detection,
    Evidence,
    ModelVersion,
    OfficerAction,
    Violation,
    ViolationReview,
)

__all__ = [
    "Base",
    "User",
    "Role",
    "Permission",
    "UserRole",
    "RevokedToken",
    "role_permissions",
    "Camera",
    "CameraRegion",
    "Vehicle",
    "VehiclePlate",
    "ModelVersion",
    "Detection",
    "Violation",
    "Evidence",
    "ViolationReview",
    "OfficerAction",
    "Notification",
    "AuditLog",
    "SystemSetting",
]
