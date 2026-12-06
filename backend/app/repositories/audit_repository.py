"""Repository for append-only audit log entries."""

from typing import Any, Dict, Optional
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


class AuditRepository:
    """Data access helper for security and compliance audit logs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add_log(
        self,
        *,
        actor_id: Optional[uuid.UUID],
        actor_email: Optional[str],
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        status: str = "success",
        details: Optional[Dict[str, Any]] = None,
    ) -> AuditLog:
        """Stage a new audit log entry in the current database transaction."""
        entry = AuditLog(
            actor_id=actor_id,
            actor_email=actor_email,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            status=status,
            details=details or {},
        )
        self.session.add(entry)
        return entry
