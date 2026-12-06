"""Repository for cameras and camera detection regions."""

from typing import List, Optional
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Camera, CameraRegion


class CameraRepository:
    """Data access helpers for CCTV cameras and ROI regions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self, camera_id: uuid.UUID, include_regions: bool = False
    ) -> Optional[Camera]:
        """Fetch a camera by UUID."""
        query = select(Camera).where(Camera.id == camera_id)
        if include_regions:
            query = query.options(selectinload(Camera.regions))
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_code(self, code: str) -> Optional[Camera]:
        """Fetch a camera by unique code (case-insensitive)."""
        result = await self.session.execute(
            select(Camera).where(func.upper(Camera.code) == code.strip().upper())
        )
        return result.scalar_one_or_none()

    async def list_cameras(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        status: Optional[str] = None,
        city: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> tuple[List[Camera], int]:
        """Return paginated cameras filtered by search, status, city, and active flag."""
        query = select(Camera)
        count_query = select(func.count(Camera.id))

        if search:
            pattern = f"%{search.strip()}%"
            expr = or_(
                Camera.code.ilike(pattern),
                Camera.name.ilike(pattern),
                Camera.location.ilike(pattern),
            )
            query = query.where(expr)
            count_query = count_query.where(expr)

        if status:
            query = query.where(Camera.status == status)
            count_query = count_query.where(Camera.status == status)

        if city:
            query = query.where(func.lower(Camera.city) == city.strip().lower())
            count_query = count_query.where(
                func.lower(Camera.city) == city.strip().lower()
            )

        if is_active is not None:
            query = query.where(Camera.is_active == is_active)
            count_query = count_query.where(Camera.is_active == is_active)

        total = int((await self.session.execute(count_query)).scalar_one())
        offset = (page - 1) * page_size
        rows = (
            (
                await self.session.execute(
                    query.order_by(Camera.created_at.desc())
                    .offset(offset)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return list(rows), total

    async def list_all_for_status(self) -> List[Camera]:
        """Return all cameras ordered by code for fleet status summary."""
        result = await self.session.execute(
            select(Camera).order_by(Camera.code.asc())
        )
        return list(result.scalars().all())

    async def list_regions(self, camera_id: uuid.UUID) -> List[CameraRegion]:
        """List all configured regions for a camera."""
        result = await self.session.execute(
            select(CameraRegion)
            .where(CameraRegion.camera_id == camera_id)
            .order_by(CameraRegion.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_region(
        self, camera_id: uuid.UUID, region_id: uuid.UUID
    ) -> Optional[CameraRegion]:
        """Fetch a single region belonging to a camera."""
        result = await self.session.execute(
            select(CameraRegion).where(
                CameraRegion.id == region_id,
                CameraRegion.camera_id == camera_id,
            )
        )
        return result.scalar_one_or_none()
