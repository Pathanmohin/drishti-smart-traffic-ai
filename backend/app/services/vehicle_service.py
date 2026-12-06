"""Vehicle registry, ANPR plate search, and deduplicated AI detection ingestion."""

from datetime import datetime, timezone
import math
from pathlib import Path
from typing import List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, inspect as sa_inspect, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Detection, User, Vehicle, VehiclePlate, Violation
from app.repositories.camera_repository import CameraRepository
from app.repositories.vehicle_repository import VehicleRepository
from app.schemas.common import PaginatedResponse
from app.schemas.vehicles import (
    VehicleDetailResponse,
    VehicleDetectionIngestRequest,
    VehicleDetectionIngestResponse,
    VehiclePlateResponse,
    VehicleResponse,
    VehicleUpdateRequest,
)
from app.services.audit_service import AuditService


def _to_vehicle_response(v: Vehicle) -> VehicleResponse:
    latest_plate_id: Optional[uuid.UUID] = None
    has_photo = False
    latest_photo_url: Optional[str] = None

    if "plates" not in sa_inspect(v).unloaded:
        plates_with_photos = [p for p in v.plates if p.plate_image_path]
        if plates_with_photos:
            newest = max(plates_with_photos, key=lambda p: p.detected_at)
            latest_plate_id = newest.id
            has_photo = True
            latest_photo_url = f"/api/v1/vehicles/{v.id}/photo"

    return VehicleResponse(
        id=v.id,
        registration_number=v.registration_number,
        vehicle_type=v.vehicle_type,
        make_model=v.make_model,
        color=v.color,
        first_detected_at=v.first_detected_at,
        last_detected_at=v.last_detected_at,
        total_detections=v.total_detections,
        latest_plate_id=latest_plate_id,
        has_photo=has_photo,
        latest_photo_url=latest_photo_url,
    )


def _to_plate_response(p: VehiclePlate) -> VehiclePlateResponse:
    return VehiclePlateResponse(
        id=p.id,
        camera_id=p.camera_id,
        raw_ocr_text=p.raw_ocr_text,
        normalized_plate=p.normalized_plate,
        ocr_confidence=p.ocr_confidence,
        needs_manual_review=p.needs_manual_review,
        plate_image_path=p.plate_image_path,
        has_photo=bool(p.plate_image_path),
        ocr_engine=p.ocr_engine,
        detected_at=p.detected_at,
    )


class VehicleService:
    """Coordinates vehicle queries, ANPR plate search, and detection deduplication."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = VehicleRepository(session)
        self.camera_repo = CameraRepository(session)

    async def list_vehicles(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        vehicle_type: Optional[str] = None,
        registration_number: Optional[str] = None,
    ) -> PaginatedResponse[VehicleResponse]:
        """List detected vehicles with optional type and registration filter."""
        vehicles, total = await self.repo.list_vehicles(
            page=page,
            page_size=page_size,
            vehicle_type=vehicle_type,
            registration_query=registration_number,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return PaginatedResponse(
            items=[_to_vehicle_response(v) for v in vehicles],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def search_by_registration(
        self, registration_number: str
    ) -> List[VehicleResponse]:
        """Search vehicles matching a partial or full registration number."""
        vehicles, _ = await self.repo.list_vehicles(
            page=1,
            page_size=50,
            registration_query=registration_number,
        )
        return [_to_vehicle_response(v) for v in vehicles]

    async def get_vehicle(self, vehicle_id: uuid.UUID) -> VehicleDetailResponse:
        """Fetch vehicle metadata and historical plate observations."""
        vehicle = await self.repo.get_by_id(vehicle_id, include_plates=True)
        if vehicle is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found.",
            )
        base = _to_vehicle_response(vehicle)
        plates = sorted(vehicle.plates, key=lambda p: p.detected_at, reverse=True)
        return VehicleDetailResponse(
            **base.model_dump(),
            plates=[_to_plate_response(p) for p in plates],
        )

    async def ingest_detection(
        self, payload: VehicleDetectionIngestRequest
    ) -> VehicleDetectionIngestResponse:
        """
        Persist a tracked vehicle detection and optional ANPR observation.

        Uses (camera_id, tracking_id) to avoid creating duplicate detection/vehicle
        counts for the same vehicle pass.
        """
        if await self.camera_repo.get_by_id(payload.camera_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera not found.",
            )

        existing_det = await self.repo.get_existing_detection(
            payload.camera_id, payload.tracking_id
        )
        detected_ts = payload.detected_at or datetime.now(timezone.utc)

        normalized_plate = (
            payload.normalized_plate.strip().upper().replace(" ", "").replace("-", "")
            if payload.normalized_plate
            else None
        )

        # Link or create Vehicle only when we have a confirmed plate (or reliable reading)
        vehicle: Optional[Vehicle] = None
        if normalized_plate and not payload.needs_manual_review:
            vehicle = await self.repo.get_by_registration(normalized_plate)
            if vehicle is None:
                vehicle = Vehicle(
                    registration_number=normalized_plate,
                    vehicle_type=payload.vehicle_type.strip().lower(),
                    first_detected_at=detected_ts,
                    last_detected_at=detected_ts,
                    total_detections=1,
                )
                self.session.add(vehicle)
                await self.session.flush()
            elif existing_det is None:
                vehicle.last_detected_at = detected_ts
                vehicle.total_detections += 1

        if existing_det is not None:
            if existing_det.vehicle_id is None and vehicle is not None:
                existing_det.vehicle_id = vehicle.id
            await self.session.commit()
            return VehicleDetectionIngestResponse(
                detection_id=existing_det.id,
                vehicle_id=existing_det.vehicle_id,
                plate_id=None,
                deduplicated=True,
            )

        detection = Detection(
            camera_id=payload.camera_id,
            vehicle_id=vehicle.id if vehicle else None,
            tracking_id=payload.tracking_id,
            detection_type="vehicle",
            label=payload.vehicle_type.strip().lower(),
            confidence=payload.confidence,
            bounding_box=payload.bounding_box,
            detected_at=detected_ts,
        )
        self.session.add(detection)
        await self.session.flush()

        plate_id: Optional[uuid.UUID] = None
        if payload.raw_ocr_text is not None or normalized_plate is not None:
            plate = VehiclePlate(
                vehicle_id=vehicle.id if vehicle else None,
                camera_id=payload.camera_id,
                raw_ocr_text=payload.raw_ocr_text or (normalized_plate or ""),
                normalized_plate=normalized_plate or "",
                ocr_confidence=payload.ocr_confidence or 0.0,
                needs_manual_review=payload.needs_manual_review,
                plate_image_path=payload.plate_image_path,
                ocr_engine=payload.ocr_engine,
                detected_at=detected_ts,
            )
            self.session.add(plate)
            await self.session.flush()
            plate_id = plate.id

        await self.session.commit()
        return VehicleDetectionIngestResponse(
            detection_id=detection.id,
            vehicle_id=vehicle.id if vehicle else None,
            plate_id=plate_id,
            deduplicated=False,
        )

    async def resolve_vehicle_photo_file(
        self,
        *,
        vehicle_id: Optional[uuid.UUID] = None,
        plate_id: Optional[uuid.UUID] = None,
        kind: str = "vehicle",
    ) -> tuple[Path, str]:
        """Resolve stored vehicle/plate JPEG securely within EVIDENCE_BASE_PATH."""
        plate: Optional[VehiclePlate] = None
        if plate_id is not None:
            plate = await self.repo.get_plate_by_id(plate_id)
        elif vehicle_id is not None:
            plate = await self.repo.get_latest_plate_with_photo(vehicle_id)

        if plate is None or not plate.plate_image_path:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No captured vehicle photo available.",
            )

        base_dir = get_settings().resolved_evidence_path.resolve()
        rel_path = plate.plate_image_path.lstrip("/")
        if kind == "plate" and rel_path.endswith("_vehicle.jpg"):
            plate_candidate = (base_dir / rel_path.replace("_vehicle.jpg", "_plate.jpg")).resolve()
            if plate_candidate.is_relative_to(base_dir) and plate_candidate.is_file():
                return plate_candidate, "image/jpeg"

        candidate = (base_dir / rel_path).resolve()
        if not candidate.is_relative_to(base_dir) or not candidate.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Captured photo file not found on storage.",
            )
        return candidate, "image/jpeg"

    async def update_vehicle(
        self,
        *,
        vehicle_id: uuid.UUID,
        payload: VehicleUpdateRequest,
        actor: User,
    ) -> VehicleDetailResponse:
        """Correct a vehicle's OCR registration plate or type, merging duplicates automatically."""
        vehicle = await self.repo.get_by_id(vehicle_id, include_plates=True)
        if vehicle is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found.",
            )

        audit = AuditService(self.session)
        new_reg: Optional[str] = None
        if payload.registration_number is not None:
            new_reg = "".join(
                ch for ch in payload.registration_number.strip().upper() if ch.isalnum()
            )
            if len(new_reg) < 4:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Registration number must contain at least 4 alphanumeric characters.",
                )

        new_type = (
            payload.vehicle_type.strip().lower()
            if payload.vehicle_type is not None
            else None
        )

        # Smart merge if correcting to an already-existing registration number
        if new_reg and new_reg != (vehicle.registration_number or ""):
            existing_target = await self.repo.get_by_registration(new_reg)
            if existing_target is not None and existing_target.id != vehicle.id:
                await self.session.execute(
                    update(VehiclePlate)
                    .where(VehiclePlate.vehicle_id == vehicle.id)
                    .values(
                        vehicle_id=existing_target.id,
                        normalized_plate=new_reg,
                        needs_manual_review=False,
                    )
                )
                await self.session.execute(
                    update(Detection)
                    .where(Detection.vehicle_id == vehicle.id)
                    .values(vehicle_id=existing_target.id)
                )
                await self.session.execute(
                    update(Violation)
                    .where(Violation.vehicle_id == vehicle.id)
                    .values(vehicle_id=existing_target.id)
                )
                existing_target.total_detections += vehicle.total_detections
                existing_target.first_detected_at = min(
                    existing_target.first_detected_at, vehicle.first_detected_at
                )
                existing_target.last_detected_at = max(
                    existing_target.last_detected_at, vehicle.last_detected_at
                )
                if new_type:
                    existing_target.vehicle_type = new_type

                old_reg = vehicle.registration_number
                old_id = vehicle.id
                target_id = existing_target.id
                await self.session.flush()
                self.session.expunge(vehicle)
                await self.session.execute(delete(Vehicle).where(Vehicle.id == old_id))
                audit.record(
                    action="vehicle.merge_correct",
                    resource_type="vehicle",
                    actor_id=actor.id,
                    actor_email=actor.email,
                    resource_id=str(target_id),
                    details={"from_plate": old_reg, "to_plate": new_reg},
                )
                await self.session.commit()
                self.session.expire_all()
                return await self.get_vehicle(target_id)

            old_reg = vehicle.registration_number
            vehicle.registration_number = new_reg
            await self.session.execute(
                update(VehiclePlate)
                .where(VehiclePlate.vehicle_id == vehicle.id)
                .values(normalized_plate=new_reg, needs_manual_review=False)
            )
            audit.record(
                action="vehicle.correct_plate",
                resource_type="vehicle",
                actor_id=actor.id,
                actor_email=actor.email,
                resource_id=str(vehicle.id),
                details={"from_plate": old_reg, "to_plate": new_reg},
            )

        if new_type:
            vehicle.vehicle_type = new_type

        await self.session.commit()
        return await self.get_vehicle(vehicle.id)

    async def delete_vehicle(self, *, vehicle_id: uuid.UUID, actor: User) -> None:
        """Delete a false-positive vehicle entry while preserving violation integrity."""
        vehicle = await self.repo.get_by_id(vehicle_id, include_plates=True)
        if vehicle is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found.",
            )
        AuditService(self.session).record(
            action="vehicle.delete",
            resource_type="vehicle",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(vehicle.id),
            details={"registration_number": vehicle.registration_number},
        )
        await self.session.delete(vehicle)
        await self.session.commit()
