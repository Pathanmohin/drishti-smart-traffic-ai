"""Service for extracting request metadata and writing audit trail records."""

from typing import Any, Dict, Optional
import uuid

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.audit_repository import AuditRepository


class AuditService:
    """Records security and administrative actions into audit_logs."""

    def __init__(self, session: AsyncSession) -> None:
        self.repo = AuditRepository(session)

    @staticmethod
    def _extract_client_info(request: Optional[Request]) -> tuple[Optional[str], Optional[str]]:
        if request is None:
            return None, None
        forwarded = request.headers.get("x-forwarded-for")
        ip_address = (
            forwarded.split(",")[0].strip()
            if forwarded
            else (request.client.host if request.client else None)
        )
        user_agent = request.headers.get("user-agent")
        if user_agent:
            user_agent = user_agent[:500]
        return ip_address, user_agent

    def record(
        self,
        *,
        action: str,
        resource_type: str,
        actor_id: Optional[uuid.UUID] = None,
        actor_email: Optional[str] = None,
        resource_id: Optional[str] = None,
        status: str = "success",
        details: Optional[Dict[str, Any]] = None,
        request: Optional[Request] = None,
    ) -> None:
        """Stage an audit log entry inside the active transaction."""
        ip_address, user_agent = self._extract_client_info(request)
        self.repo.add_log(
            actor_id=actor_id,
            actor_email=actor_email,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            status=status,
            details=details,
        )
