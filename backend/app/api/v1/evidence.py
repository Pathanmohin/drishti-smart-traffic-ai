"""Evidence metadata, secure media streaming, and SHA-256 integrity endpoints."""

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.violations import EvidenceIntegrityResponse, EvidenceResponse
from app.services.violation_service import ViolationService

router = APIRouter(tags=["Evidence"])


@router.get(
    "/evidence/{evidence_id}",
    response_model=EvidenceResponse,
    summary="Get evidence bundle metadata and checksum",
)
async def get_evidence(
    evidence_id: uuid.UUID,
    _: User = Depends(require_permissions("evidence:read")),
    db: AsyncSession = Depends(get_db),
) -> EvidenceResponse:
    """Return tamper-evident evidence file metadata."""
    service = ViolationService(db)
    return await service.get_evidence(evidence_id)


@router.get(
    "/violations/{violation_id}/evidence",
    response_model=EvidenceResponse,
    summary="Get evidence bundle linked to a specific violation",
)
async def get_violation_evidence(
    violation_id: uuid.UUID,
    _: User = Depends(require_permissions("evidence:read")),
    db: AsyncSession = Depends(get_db),
) -> EvidenceResponse:
    """Return evidence metadata for a violation."""
    service = ViolationService(db)
    return await service.get_evidence_for_violation(violation_id)


@router.get(
    "/evidence/{evidence_id}/media/{artifact}",
    summary="Stream protected evidence image or video artifact",
)
async def get_evidence_media(
    evidence_id: uuid.UUID,
    artifact: str,
    actor: User = Depends(require_permissions("evidence:read")),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Serve authorized evidence image/video safely inside EVIDENCE_BASE_PATH."""
    service = ViolationService(db)
    file_path, media_type = await service.resolve_evidence_file(
        evidence_id=evidence_id,
        artifact=artifact,
        actor=actor,
    )
    return FileResponse(path=str(file_path), media_type=media_type)


@router.get(
    "/evidence/{evidence_id}/verify",
    response_model=EvidenceIntegrityResponse,
    summary="Verify evidence artifacts against SHA-256 manifest checksum",
)
async def verify_evidence(
    evidence_id: uuid.UUID,
    _: User = Depends(require_permissions("evidence:read")),
    db: AsyncSession = Depends(get_db),
) -> EvidenceIntegrityResponse:
    """Recompute file hashes and verify tamper-evidence integrity."""
    service = ViolationService(db)
    return await service.verify_evidence_integrity(evidence_id)
