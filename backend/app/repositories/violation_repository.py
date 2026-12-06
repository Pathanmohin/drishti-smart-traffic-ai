"""Repository for violations, evidence records, reviews, and officer actions."""

from datetime import datetime
from typing import List, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Camera, Evidence, Vehicle, VehiclePlate, Violation, ViolationReview


class ViolationRepository:
    """Data access helpers for traffic violations and tamper-evident evidence."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self, violation_id: uuid.UUID, include_details: bool = False
    ) -> Optional[Violation]:
        """Fetch a violation by UUID with optional evidence and review history."""
        query = select(Violation).where(Violation.id == violation_id)
        if include_details:
            query = query.options(
                selectinload(Violation.evidence),
                selectinload(Violation.reviews),
            ).execution_options(populate_existing=True)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def list_violations(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        registration_number: Optional[str] = None,
        camera_id: Optional[uuid.UUID] = None,
        violation_type: Optional[str] = None,
        review_status: Optional[str] = None,
        challan_status: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        is_demo_data: Optional[bool] = None,
    ) -> tuple[List[tuple[Violation, Optional[Camera], Optional[Vehicle], Optional[VehiclePlate]]], int]:
        """Return paginated violations joined with camera, vehicle, and plate info."""
        base_from = (
            select(Violation, Camera, Vehicle, VehiclePlate)
            .outerjoin(Camera, Camera.id == Violation.camera_id)
            .outerjoin(Vehicle, Vehicle.id == Violation.vehicle_id)
            .outerjoin(VehiclePlate, VehiclePlate.id == Violation.plate_id)
        )
        count_query = (
            select(func.count(Violation.id))
            .select_from(Violation)
            .outerjoin(Vehicle, Vehicle.id == Violation.vehicle_id)
            .outerjoin(VehiclePlate, VehiclePlate.id == Violation.plate_id)
        )

        filters = []
        if registration_number:
            clean = (
                registration_number.strip().upper().replace(" ", "").replace("-", "")
            )
            pattern = f"%{clean}%"
            filters.append(
                Vehicle.registration_number.ilike(pattern)
                | VehiclePlate.normalized_plate.ilike(pattern)
            )
        if camera_id is not None:
            filters.append(Violation.camera_id == camera_id)
        if violation_type:
            filters.append(Violation.violation_type == violation_type.strip().lower())
        if review_status:
            filters.append(Violation.review_status == review_status.strip().lower())
        if challan_status:
            filters.append(Violation.challan_status == challan_status.strip().lower())
        if date_from is not None:
            filters.append(Violation.detected_at >= date_from)
        if date_to is not None:
            filters.append(Violation.detected_at <= date_to)
        if is_demo_data is not None:
            filters.append(Violation.is_demo_data == is_demo_data)

        for cond in filters:
            base_from = base_from.where(cond)
            count_query = count_query.where(cond)

        total = int((await self.session.execute(count_query)).scalar_one())
        offset = (page - 1) * page_size
        rows = (
            await self.session.execute(
                base_from.order_by(Violation.detected_at.desc())
                .offset(offset)
                .limit(page_size)
            )
        ).all()
        return [(r[0], r[1], r[2], r[3]) for r in rows], total

    async def get_evidence_by_id(self, evidence_id: uuid.UUID) -> Optional[Evidence]:
        """Fetch an Evidence record by UUID."""
        result = await self.session.execute(
            select(Evidence).where(Evidence.id == evidence_id)
        )
        return result.scalar_one_or_none()

    async def get_evidence_by_violation_id(
        self, violation_id: uuid.UUID
    ) -> Optional[Evidence]:
        """Fetch an Evidence record by parent violation UUID."""
        result = await self.session.execute(
            select(Evidence).where(Evidence.violation_id == violation_id)
        )
        return result.scalar_one_or_none()

    async def get_statistics(self) -> dict:
        """Compute grouped counts across review_status, violation_type, and challan_status."""
        review_rows = (
            await self.session.execute(
                select(Violation.review_status, func.count(Violation.id)).group_by(
                    Violation.review_status
                )
            )
        ).all()
        type_rows = (
            await self.session.execute(
                select(Violation.violation_type, func.count(Violation.id)).group_by(
                    Violation.violation_type
                )
            )
        ).all()
        challan_rows = (
            await self.session.execute(
                select(Violation.challan_status, func.count(Violation.id)).group_by(
                    Violation.challan_status
                )
            )
        ).all()

        by_review = {str(k): int(v) for k, v in review_rows}
        by_type = {str(k): int(v) for k, v in type_rows}
        by_challan = {str(k): int(v) for k, v in challan_rows}
        total = sum(by_review.values())
        return {
            "total": total,
            "pending": by_review.get("pending", 0),
            "manual_verification_required": by_review.get(
                "manual_verification_required", 0
            ),
            "approved": by_review.get("approved", 0),
            "rejected": by_review.get("rejected", 0),
            "appealed": by_review.get("appealed", 0),
            "by_type": by_type,
            "by_challan_status": by_challan,
        }
