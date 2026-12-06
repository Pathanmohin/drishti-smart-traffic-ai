"""Violation listing, statistics, AI ingestion, officer review, and appeal endpoints."""

from datetime import datetime
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.common import PaginatedResponse
from app.schemas.violations import (
    ViolationAppealRequest,
    ViolationCreateRequest,
    ViolationDetailResponse,
    ViolationReviewRequest,
    ViolationStatisticsResponse,
    ViolationSummaryResponse,
)
from app.services.challan_pdf import build_echallan_pdf
from app.services.violation_service import ViolationService

router = APIRouter(prefix="/violations", tags=["Violations"])


@router.get(
    "",
    response_model=PaginatedResponse[ViolationSummaryResponse],
    summary="List traffic violations with search and filtering",
)
async def list_violations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    registration_number: Optional[str] = Query(default=None, max_length=32),
    camera_id: Optional[uuid.UUID] = Query(default=None),
    violation_type: Optional[str] = Query(default=None, max_length=64),
    review_status: Optional[str] = Query(default=None, max_length=32),
    challan_status: Optional[str] = Query(default=None, max_length=32),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    is_demo_data: Optional[bool] = Query(default=None),
    _: User = Depends(require_permissions("violations:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ViolationSummaryResponse]:
    """Return paginated violations filtered by plate, camera, category, date, or status."""
    service = ViolationService(db)
    return await service.list_violations(
        page=page,
        page_size=page_size,
        registration_number=registration_number,
        camera_id=camera_id,
        violation_type=violation_type,
        review_status=review_status,
        challan_status=challan_status,
        date_from=date_from,
        date_to=date_to,
        is_demo_data=is_demo_data,
    )


@router.get(
    "/statistics",
    response_model=ViolationStatisticsResponse,
    summary="Get violation counts grouped by status and category",
)
async def get_violation_statistics(
    _: User = Depends(require_permissions("violations:read")),
    db: AsyncSession = Depends(get_db),
) -> ViolationStatisticsResponse:
    """Return overall violation statistics."""
    service = ViolationService(db)
    return await service.get_statistics()


@router.post(
    "",
    response_model=ViolationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a detected traffic violation and evidence package",
)
async def create_violation(
    payload: ViolationCreateRequest,
    request: Request,
    actor: User = Depends(require_permissions("cameras:control")),
    db: AsyncSession = Depends(get_db),
) -> ViolationDetailResponse:
    """Persist a violation + evidence checksum, notify officers, and broadcast WS alert."""
    service = ViolationService(db)
    return await service.ingest_violation(
        payload=payload,
        actor=actor,
        request=request,
    )


@router.get(
    "/{violation_id}",
    response_model=ViolationDetailResponse,
    summary="Get full violation details, evidence metadata, and review history",
)
async def get_violation(
    violation_id: uuid.UUID,
    _: User = Depends(require_permissions("violations:read")),
    db: AsyncSession = Depends(get_db),
) -> ViolationDetailResponse:
    """Return complete violation details for officer inspection."""
    service = ViolationService(db)
    return await service.get_violation_detail(violation_id)


@router.post(
    "/{violation_id}/review",
    response_model=ViolationDetailResponse,
    summary="Approve, reject, or request manual verification on a violation",
)
async def review_violation(
    violation_id: uuid.UUID,
    payload: ViolationReviewRequest,
    request: Request,
    reviewer: User = Depends(require_permissions("violations:review")),
    db: AsyncSession = Depends(get_db),
) -> ViolationDetailResponse:
    """Record officer decision, remarks, audit trail, and simulated dev challan."""
    service = ViolationService(db)
    return await service.review_violation(
        violation_id=violation_id,
        payload=payload,
        reviewer=reviewer,
        request=request,
    )


@router.post(
    "/{violation_id}/appeal",
    response_model=ViolationDetailResponse,
    summary="Record an appeal or correction request for a violation",
)
async def appeal_violation(
    violation_id: uuid.UUID,
    payload: ViolationAppealRequest,
    request: Request,
    actor: User = Depends(require_permissions("violations:review")),
    db: AsyncSession = Depends(get_db),
) -> ViolationDetailResponse:
    """Flag a reviewed violation as appealed with documented remarks."""
    service = ViolationService(db)
    return await service.appeal_violation(
        violation_id=violation_id,
        payload=payload,
        actor=actor,
        request=request,
    )


@router.get(
    "/{violation_id}/challan-pdf",
    summary="Download printable PDF E-Challan receipt with SHA-256 verification details",
)
async def download_echallan_pdf(
    violation_id: uuid.UUID,
    _: User = Depends(require_permissions("violations:read")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Generate and download an official E-Challan receipt PDF."""
    detail = await ViolationService(db).get_violation_detail(violation_id)
    pdf_bytes = build_echallan_pdf(detail)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="echallan_{detail.reference_code}.pdf"'
        },
    )
