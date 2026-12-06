"""Public citizen E-Challan verification & online dispute appeal endpoints."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified

from app.database.session import get_db
from app.models import Camera, Notification, User, Vehicle, Violation
from app.services.challan_pdf import build_echallan_pdf, compute_fine_inr
from app.services.violation_service import ViolationService
from app.services.watchlist_service import normalize_plate_key

router = APIRouter(prefix="/public", tags=["Citizen Portal"])


class PublicChallanSummary(BaseModel):
    """Sanitized public challan status item (no internal officer PII exposed)."""

    reference_code: str
    registration_number: str
    violation_type: str
    detected_at: datetime
    camera_location: Optional[str] = None
    review_status: str
    challan_status: str
    fine_amount_inr: int
    appeal_status: Optional[str] = None
    evidence_checksum_prefix: Optional[str] = None


class PublicAppealRequest(BaseModel):
    """Citizen appeal submission payload validated against vehicle plate."""

    registration_number: str = Field(min_length=4, max_length=32)
    reason: str = Field(min_length=5, max_length=1000)
    contact: Optional[str] = Field(default=None, max_length=100)


@router.get(
    "/challans",
    response_model=List[PublicChallanSummary],
    summary="Public citizen E-Challan lookup by vehicle registration number",
)
async def lookup_public_challans(
    registration_number: str = Query(..., min_length=4, max_length=32),
    db: AsyncSession = Depends(get_db),
) -> List[PublicChallanSummary]:
    """Return non-PII violation/challan records matching exact registration plate."""
    plate_key = normalize_plate_key(registration_number)
    rows = (
        await db.execute(
            select(Violation, Camera, Vehicle)
            .join(Camera, Violation.camera_id == Camera.id)
            .join(Vehicle, Violation.vehicle_id == Vehicle.id)
            .options(selectinload(Violation.evidence))
            .where(func.upper(Vehicle.registration_number) == plate_key)
            .order_by(Violation.detected_at.desc())
            .limit(50)
        )
    ).all()

    results: List[PublicChallanSummary] = []
    for viol, cam, veh in rows:
        meta = viol.metadata_json or {}
        prior = int(meta.get("past_violation_count", 0) or 0)
        fine_inr = int(
            meta.get("fine_amount_inr") or compute_fine_inr(viol.violation_type, prior)
        )
        appeal_info = meta.get("citizen_appeal") or {}
        results.append(
            PublicChallanSummary(
                reference_code=viol.reference_code,
                registration_number=veh.registration_number or plate_key,
                violation_type=viol.violation_type,
                detected_at=viol.detected_at,
                camera_location=cam.location,
                review_status=viol.review_status,
                challan_status=viol.challan_status,
                fine_amount_inr=fine_inr,
                appeal_status=appeal_info.get("status"),
                evidence_checksum_prefix=(
                    viol.evidence.checksum[:16] if viol.evidence else None
                ),
            )
        )
    return results


@router.post(
    "/challans/{reference_code}/appeal",
    response_model=PublicChallanSummary,
    summary="Submit a citizen dispute/appeal against an E-Challan",
)
async def submit_public_appeal(
    reference_code: str,
    payload: PublicAppealRequest,
    db: AsyncSession = Depends(get_db),
) -> PublicChallanSummary:
    """Validate ownership plate match, mark violation appealed, and notify officers."""
    plate_key = normalize_plate_key(payload.registration_number)
    row = (
        await db.execute(
            select(Violation, Camera, Vehicle)
            .join(Camera, Violation.camera_id == Camera.id)
            .join(Vehicle, Violation.vehicle_id == Vehicle.id)
            .options(selectinload(Violation.evidence))
            .where(func.upper(Violation.reference_code) == reference_code.strip().upper())
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="E-Challan reference code not found.",
        )

    viol, cam, veh = row
    if normalize_plate_key(veh.registration_number or "") != plate_key:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Registration number does not match this E-Challan.",
        )

    viol.review_status = "appealed"
    meta = dict(viol.metadata_json or {})
    meta["citizen_appeal"] = {
        "status": "submitted",
        "reason": payload.reason.strip(),
        "contact": payload.contact.strip() if payload.contact else None,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }
    viol.metadata_json = meta
    flag_modified(viol, "metadata_json")

    users = (
        (await db.execute(select(User).where(User.is_active == True)))  # noqa: E712
        .scalars()
        .all()
    )
    for u in users:
        db.add(
            Notification(
                user_id=u.id,
                violation_id=viol.id,
                camera_id=cam.id,
                title=f"Citizen Appeal: {viol.reference_code}",
                message=f"Plate {veh.registration_number}: {payload.reason.strip()[:120]}",
                severity="warning",
            )
        )
    await db.commit()

    prior = int(meta.get("past_violation_count", 0) or 0)
    fine_inr = int(
        meta.get("fine_amount_inr") or compute_fine_inr(viol.violation_type, prior)
    )
    return PublicChallanSummary(
        reference_code=viol.reference_code,
        registration_number=veh.registration_number or plate_key,
        violation_type=viol.violation_type,
        detected_at=viol.detected_at,
        camera_location=cam.location,
        review_status=viol.review_status,
        challan_status=viol.challan_status,
        fine_amount_inr=fine_inr,
        appeal_status="submitted",
        evidence_checksum_prefix=viol.evidence.checksum[:16] if viol.evidence else None,
    )


@router.get(
    "/challans/{reference_code}/pdf",
    summary="Download verified E-Challan PDF receipt for citizen portal",
)
async def download_public_challan_pdf(
    reference_code: str,
    registration_number: str = Query(..., min_length=4, max_length=32),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Verify matching plate and return printable E-Challan PDF receipt."""
    plate_key = normalize_plate_key(registration_number)
    row = (
        await db.execute(
            select(Violation, Vehicle)
            .join(Vehicle, Violation.vehicle_id == Vehicle.id)
            .where(func.upper(Violation.reference_code) == reference_code.strip().upper())
        )
    ).first()
    if row is None or normalize_plate_key(row[1].registration_number or "") != plate_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Matching E-Challan not found.",
        )
    detail = await ViolationService(db).get_violation_detail(row[0].id)
    pdf_bytes = build_echallan_pdf(detail)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="echallan_{detail.reference_code}.pdf"'
        },
    )
