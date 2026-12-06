"""Repository for vehicles, ANPR plate readings, and tracked detections."""

from typing import List, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Detection, Vehicle, VehiclePlate


class VehicleRepository:
    """Data access helpers for vehicles, plates, and detections."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self, vehicle_id: uuid.UUID, include_plates: bool = False
    ) -> Optional[Vehicle]:
        """Fetch a vehicle by UUID."""
        query = select(Vehicle).where(Vehicle.id == vehicle_id)
        if include_plates:
            query = query.options(selectinload(Vehicle.plates))
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_registration(self, registration_number: str) -> Optional[Vehicle]:
        """Find a vehicle by exact normalized registration number."""
        norm = registration_number.strip().upper().replace(" ", "").replace("-", "")
        result = await self.session.execute(
            select(Vehicle).where(func.upper(Vehicle.registration_number) == norm)
        )
        return result.scalar_one_or_none()

    async def get_existing_detection(
        self, camera_id: uuid.UUID, tracking_id: str
    ) -> Optional[Detection]:
        """Check if a detection for this camera + tracking_id already exists."""
        result = await self.session.execute(
            select(Detection).where(
                Detection.camera_id == camera_id,
                Detection.tracking_id == tracking_id,
                Detection.detection_type == "vehicle",
            )
        )
        return result.scalar_one_or_none()

    async def get_plate_by_id(self, plate_id: uuid.UUID) -> Optional[VehiclePlate]:
        """Fetch an individual VehiclePlate observation by UUID."""
        result = await self.session.execute(
            select(VehiclePlate).where(VehiclePlate.id == plate_id)
        )
        return result.scalar_one_or_none()

    async def get_latest_plate_with_photo(
        self, vehicle_id: uuid.UUID
    ) -> Optional[VehiclePlate]:
        """Return the most recent plate observation with a captured JPEG path."""
        result = await self.session.execute(
            select(VehiclePlate)
            .where(
                VehiclePlate.vehicle_id == vehicle_id,
                VehiclePlate.plate_image_path.is_not(None),
            )
            .order_by(VehiclePlate.detected_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_vehicles(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        vehicle_type: Optional[str] = None,
        registration_query: Optional[str] = None,
    ) -> tuple[List[Vehicle], int]:
        """Return paginated vehicles filtered by vehicle_type or plate substring."""
        query = select(Vehicle).options(selectinload(Vehicle.plates))
        count_query = select(func.count(Vehicle.id))

        if vehicle_type:
            query = query.where(Vehicle.vehicle_type == vehicle_type.strip().lower())
            count_query = count_query.where(
                Vehicle.vehicle_type == vehicle_type.strip().lower()
            )

        if registration_query:
            clean = (
                registration_query.strip().upper().replace(" ", "").replace("-", "")
            )
            pattern = f"%{clean}%"
            query = query.where(Vehicle.registration_number.ilike(pattern))
            count_query = count_query.where(Vehicle.registration_number.ilike(pattern))

        total = int((await self.session.execute(count_query)).scalar_one())
        offset = (page - 1) * page_size
        rows = (
            (
                await self.session.execute(
                    query.order_by(Vehicle.last_detected_at.desc())
                    .offset(offset)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return list(rows), total
