"""Violation lifecycle, evidence integrity, officer review, and simulated challan service."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Dict, Optional, Tuple
import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.integrations.government import MockVahanAdapter, SimulatedEChallanAdapter
from app.models import (
    Camera,
    Evidence,
    Notification,
    OfficerAction,
    User,
    Vehicle,
    VehiclePlate,
    Violation,
    ViolationReview,
)
from app.repositories.camera_repository import CameraRepository
from app.repositories.vehicle_repository import VehicleRepository
from app.repositories.violation_repository import ViolationRepository
from app.schemas.common import PaginatedResponse
from app.schemas.violations import (
    EvidenceIntegrityResponse,
    EvidenceResponse,
    ViolationAppealRequest,
    ViolationCreateRequest,
    ViolationDetailResponse,
    ViolationReviewItemResponse,
    ViolationReviewRequest,
    ViolationStatisticsResponse,
    ViolationSummaryResponse,
)
from app.services.audit_service import AuditService
from app.services.websocket_manager import ws_alert_manager


def _to_evidence_response(ev: Evidence) -> EvidenceResponse:
    return EvidenceResponse(
        id=ev.id,
        violation_id=ev.violation_id,
        original_image_path=ev.original_image_path,
        annotated_image_path=ev.annotated_image_path,
        vehicle_crop_path=ev.vehicle_crop_path,
        plate_image_path=ev.plate_image_path,
        video_clip_path=ev.video_clip_path,
        checksum=ev.checksum,
        model_version=ev.model_version,
        retention_until=ev.retention_until,
        created_at=ev.created_at,
    )


def _to_violation_summary(
    v: Violation,
    camera: Optional[Camera],
    vehicle: Optional[Vehicle],
    plate: Optional[VehiclePlate],
) -> ViolationSummaryResponse:
    reg_num = (
        vehicle.registration_number
        if vehicle and vehicle.registration_number
        else (plate.normalized_plate if plate and plate.normalized_plate else None)
    )
    return ViolationSummaryResponse(
        id=v.id,
        reference_code=v.reference_code,
        camera_id=v.camera_id,
        camera_name=camera.name if camera else None,
        camera_location=camera.location if camera else None,
        vehicle_id=v.vehicle_id,
        registration_number=reg_num,
        vehicle_type=vehicle.vehicle_type if vehicle else None,
        tracking_id=v.tracking_id,
        violation_type=v.violation_type,
        detected_at=v.detected_at,
        confidence=v.confidence,
        signal_state=v.signal_state,
        evidence_id=v.evidence_id,
        review_status=v.review_status,
        challan_status=v.challan_status,
        is_demo_data=v.is_demo_data,
        created_at=v.created_at,
    )


class ViolationService:
    """Coordinates violation creation, evidence access, officer review, and audits."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ViolationRepository(session)
        self.camera_repo = CameraRepository(session)
        self.vehicle_repo = VehicleRepository(session)
        self.audit = AuditService(session)
        self.settings = get_settings()
        self.vahan_adapter = MockVahanAdapter()
        self.echallan_adapter = SimulatedEChallanAdapter()

    async def ingest_violation(
        self,
        *,
        payload: ViolationCreateRequest,
        actor: User,
        request: Optional[Request] = None,
    ) -> ViolationDetailResponse:
        """Persist a detected violation + tamper-evident evidence bundle and alert officers."""
        camera = await self.camera_repo.get_by_id(payload.camera_id)
        if camera is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Camera not found.",
            )

        detected_ts = payload.detected_at or datetime.now(timezone.utc)
        norm_plate = (
            payload.registration_number.strip().upper().replace(" ", "").replace("-", "")
            if payload.registration_number
            else None
        )

        vehicle: Optional[Vehicle] = None
        if norm_plate and not payload.needs_plate_manual_review:
            vehicle = await self.vehicle_repo.get_by_registration(norm_plate)
            if vehicle is None:
                vehicle = Vehicle(
                    registration_number=norm_plate,
                    vehicle_type=(payload.vehicle_type or "other").strip().lower(),
                    first_detected_at=detected_ts,
                    last_detected_at=detected_ts,
                    total_detections=1,
                )
                self.session.add(vehicle)
                await self.session.flush()

        plate_row: Optional[VehiclePlate] = None
        if norm_plate or payload.raw_ocr_text:
            plate_row = VehiclePlate(
                vehicle_id=vehicle.id if vehicle else None,
                camera_id=camera.id,
                raw_ocr_text=payload.raw_ocr_text or (norm_plate or ""),
                normalized_plate=norm_plate or "",
                ocr_confidence=payload.ocr_confidence or 0.0,
                needs_manual_review=payload.needs_plate_manual_review,
                plate_image_path=payload.plate_image_path,
                detected_at=detected_ts,
            )
            self.session.add(plate_row)
            await self.session.flush()

        ref_code = (
            f"JPR-{detected_ts.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        )
        violation = Violation(
            reference_code=ref_code,
            camera_id=camera.id,
            vehicle_id=vehicle.id if vehicle else None,
            plate_id=plate_row.id if plate_row else None,
            tracking_id=payload.tracking_id,
            violation_type=payload.violation_type.strip().lower(),
            detected_at=detected_ts,
            confidence=payload.confidence,
            signal_state=payload.signal_state,
            review_status=payload.review_status,
            challan_status="not_issued",
            is_demo_data=payload.is_demo_data,
            metadata_json=payload.metadata_json,
        )
        self.session.add(violation)
        await self.session.flush()

        retention_until = detected_ts + timedelta(
            days=self.settings.EVIDENCE_RETENTION_DAYS
        )
        evidence = Evidence(
            violation_id=violation.id,
            original_image_path=payload.original_image_path,
            annotated_image_path=payload.annotated_image_path,
            vehicle_crop_path=payload.vehicle_crop_path,
            plate_image_path=payload.plate_image_path,
            video_clip_path=payload.video_clip_path,
            checksum=payload.checksum,
            model_version=payload.model_version,
            retention_until=retention_until,
        )
        self.session.add(evidence)
        await self.session.flush()
        violation.evidence_id = evidence.id

        # Notify active officers/supervisors
        active_users = (
            (await self.session.execute(select(User).where(User.is_active == True)))  # noqa: E712
            .scalars()
            .all()
        )
        for u in active_users:
            self.session.add(
                Notification(
                    user_id=u.id,
                    violation_id=violation.id,
                    camera_id=camera.id,
                    title=f"New {violation.violation_type.replace('_', ' ').title()} Alert",
                    message=(
                        f"{camera.name}: {norm_plate or 'Plate pending review'} "
                        f"({violation.reference_code})"
                    ),
                    severity=(
                        "warning"
                        if violation.review_status == "manual_verification_required"
                        else "alert"
                    ),
                )
            )

        self.audit.record(
            action="violation.ingest",
            resource_type="violation",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(violation.id),
            details={"reference_code": ref_code, "type": violation.violation_type},
            request=request,
        )
        await self.session.commit()

        detail = await self.get_violation_detail(violation.id)
        await ws_alert_manager.broadcast(
            "violation.created",
            {
                "id": str(detail.id),
                "reference_code": detail.reference_code,
                "camera_id": str(detail.camera_id),
                "camera_name": detail.camera_name,
                "violation_type": detail.violation_type,
                "registration_number": detail.registration_number,
                "review_status": detail.review_status,
                "detected_at": detail.detected_at.isoformat(),
            },
        )
        return detail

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
    ) -> PaginatedResponse[ViolationSummaryResponse]:
        """List violations with search and multi-field filtering."""
        rows, total = await self.repo.list_violations(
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
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return PaginatedResponse(
            items=[_to_violation_summary(v, cam, veh, pl) for v, cam, veh, pl in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_violation_detail(
        self, violation_id: uuid.UUID
    ) -> ViolationDetailResponse:
        """Fetch full violation metadata, evidence, review history, and mock VAHAN info."""
        violation = await self.repo.get_by_id(violation_id, include_details=True)
        if violation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Violation not found.",
            )

        camera = await self.camera_repo.get_by_id(violation.camera_id)
        vehicle = (
            await self.vehicle_repo.get_by_id(violation.vehicle_id)
            if violation.vehicle_id
            else None
        )
        plate: Optional[VehiclePlate] = None
        if violation.plate_id:
            plate = (
                await self.session.execute(
                    select(VehiclePlate).where(VehiclePlate.id == violation.plate_id)
                )
            ).scalar_one_or_none()

        reviewer_ids = {r.reviewer_id for r in violation.reviews}
        reviewer_names: Dict[uuid.UUID, str] = {}
        if reviewer_ids:
            users = (
                (await self.session.execute(select(User).where(User.id.in_(reviewer_ids))))
                .scalars()
                .all()
            )
            reviewer_names = {u.id: u.full_name for u in users}

        summary = _to_violation_summary(violation, camera, vehicle, plate)
        vahan_preview = None
        if summary.registration_number:
            vahan_rec = await self.vahan_adapter.lookup_vehicle(
                summary.registration_number
            )
            if vahan_rec is not None:
                vahan_preview = {
                    "registration_number": vahan_rec.registration_number,
                    "vehicle_class": vahan_rec.vehicle_class,
                    "make_model": vahan_rec.make_model,
                    "registration_rto": vahan_rec.registration_rto,
                    "is_simulated": vahan_rec.is_simulated,
                }

        reviews_sorted = sorted(
            violation.reviews, key=lambda r: r.reviewed_at, reverse=True
        )
        return ViolationDetailResponse(
            **summary.model_dump(),
            metadata_json=violation.metadata_json,
            evidence=(
                _to_evidence_response(violation.evidence)
                if violation.evidence
                else None
            ),
            reviews=[
                ViolationReviewItemResponse(
                    id=r.id,
                    reviewer_id=r.reviewer_id,
                    reviewer_name=reviewer_names.get(r.reviewer_id),
                    action=r.action,
                    previous_status=r.previous_status,
                    new_status=r.new_status,
                    remarks=r.remarks,
                    reviewed_at=r.reviewed_at,
                )
                for r in reviews_sorted
            ],
            vahan_preview=vahan_preview,
        )

    async def review_violation(
        self,
        *,
        violation_id: uuid.UUID,
        payload: ViolationReviewRequest,
        reviewer: User,
        request: Optional[Request] = None,
    ) -> ViolationDetailResponse:
        """Record an officer's approval, rejection, or manual-verification decision."""
        violation = await self.repo.get_by_id(violation_id, include_details=True)
        if violation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Violation not found.",
            )

        previous_status = violation.review_status
        new_status = payload.action
        violation.review_status = new_status

        challan_details: Dict[str, object] = {}
        if new_status == "approved":
            if self.settings.SIMULATE_CHALLAN_IN_DEV:
                vehicle = (
                    await self.vehicle_repo.get_by_id(violation.vehicle_id)
                    if violation.vehicle_id
                    else None
                )
                ch_res = await self.echallan_adapter.submit_approved_violation(
                    violation_id=violation.id,
                    reference_code=violation.reference_code,
                    violation_type=violation.violation_type,
                    registration_number=(
                        vehicle.registration_number if vehicle else None
                    ),
                )
                violation.challan_status = ch_res.challan_status
                challan_details = {
                    "challan_reference": ch_res.challan_reference,
                    "is_simulated": ch_res.is_simulated,
                }
            else:
                violation.challan_status = "pending_submission"
        elif new_status == "rejected":
            violation.challan_status = "cancelled"

        self.session.add(
            ViolationReview(
                violation_id=violation.id,
                reviewer_id=reviewer.id,
                action=payload.action,
                previous_status=previous_status,
                new_status=new_status,
                remarks=payload.remarks,
            )
        )
        self.session.add(
            OfficerAction(
                officer_id=reviewer.id,
                violation_id=violation.id,
                camera_id=violation.camera_id,
                action_type=f"violation_{payload.action}",
                details={
                    "previous_status": previous_status,
                    "new_status": new_status,
                    "remarks": payload.remarks,
                    **challan_details,
                },
            )
        )
        self.audit.record(
            action="violation.review",
            resource_type="violation",
            actor_id=reviewer.id,
            actor_email=reviewer.email,
            resource_id=str(violation.id),
            details={
                "action": payload.action,
                "previous_status": previous_status,
                "new_status": new_status,
                **challan_details,
            },
            request=request,
        )
        await self.session.commit()

        detail = await self.get_violation_detail(violation.id)
        await ws_alert_manager.broadcast(
            "violation.reviewed",
            {
                "id": str(detail.id),
                "reference_code": detail.reference_code,
                "review_status": detail.review_status,
                "challan_status": detail.challan_status,
            },
        )
        return detail

    async def appeal_violation(
        self,
        *,
        violation_id: uuid.UUID,
        payload: ViolationAppealRequest,
        actor: User,
        request: Optional[Request] = None,
    ) -> ViolationDetailResponse:
        """Mark a violation as appealed for supervisor re-review."""
        violation = await self.repo.get_by_id(violation_id)
        if violation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Violation not found.",
            )
        previous = violation.review_status
        violation.review_status = "appealed"
        self.session.add(
            ViolationReview(
                violation_id=violation.id,
                reviewer_id=actor.id,
                action="appeal_updated",
                previous_status=previous,
                new_status="appealed",
                remarks=payload.remarks,
            )
        )
        self.audit.record(
            action="violation.appeal",
            resource_type="violation",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(violation.id),
            details={"previous_status": previous},
            request=request,
        )
        await self.session.commit()
        return await self.get_violation_detail(violation.id)

    async def get_statistics(self) -> ViolationStatisticsResponse:
        """Return aggregated violation stats."""
        stats = await self.repo.get_statistics()
        return ViolationStatisticsResponse(**stats)

    async def get_evidence(self, evidence_id: uuid.UUID) -> EvidenceResponse:
        """Fetch evidence metadata by UUID."""
        ev = await self.repo.get_evidence_by_id(evidence_id)
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evidence record not found.",
            )
        return _to_evidence_response(ev)

    async def get_evidence_for_violation(
        self, violation_id: uuid.UUID
    ) -> EvidenceResponse:
        """Fetch evidence metadata for a violation."""
        ev = await self.repo.get_evidence_by_violation_id(violation_id)
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evidence record not found for violation.",
            )
        return _to_evidence_response(ev)

    async def resolve_evidence_file(
        self,
        *,
        evidence_id: uuid.UUID,
        artifact: str,
        actor: User,
    ) -> Tuple[Path, str]:
        """Resolve an evidence artifact path safely inside EVIDENCE_BASE_PATH."""
        ev = await self.repo.get_evidence_by_id(evidence_id)
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evidence record not found.",
            )

        mapping = {
            "original": (ev.original_image_path, "image/jpeg"),
            "annotated": (ev.annotated_image_path, "image/jpeg"),
            "vehicle": (ev.vehicle_crop_path, "image/jpeg"),
            "plate": (ev.plate_image_path, "image/jpeg"),
            "clip": (ev.video_clip_path, "video/mp4"),
        }
        if artifact not in mapping:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid evidence artifact type.",
            )

        rel_path, media_type = mapping[artifact]
        if not rel_path:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Artifact '{artifact}' is not available for this evidence record.",
            )

        base = self.settings.resolved_evidence_path
        resolved = (base / rel_path).resolve()
        if not resolved.is_relative_to(base):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid evidence path.",
            )
        if not resolved.exists() or not resolved.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evidence artifact file missing on storage.",
            )

        self.session.add(
            OfficerAction(
                officer_id=actor.id,
                violation_id=ev.violation_id,
                action_type="evidence_viewed",
                details={"evidence_id": str(ev.id), "artifact": artifact},
            )
        )
        await self.session.commit()
        return resolved, media_type

    async def verify_evidence_integrity(
        self, evidence_id: uuid.UUID
    ) -> EvidenceIntegrityResponse:
        """Verify local artifact SHA-256 hashes against manifest.json & stored checksum."""
        ev = await self.repo.get_evidence_by_id(evidence_id)
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evidence record not found.",
            )

        base = self.settings.resolved_evidence_path
        orig_path = (base / ev.original_image_path).resolve()
        if not orig_path.is_relative_to(base):
            return EvidenceIntegrityResponse(
                evidence_id=ev.id,
                verified=False,
                message="Invalid evidence storage path.",
                stored_checksum=ev.checksum,
            )

        manifest_path = orig_path.parent / "manifest.json"
        if not manifest_path.exists():
            return EvidenceIntegrityResponse(
                evidence_id=ev.id,
                verified=False,
                message="Local manifest.json not found on storage.",
                stored_checksum=ev.checksum,
            )

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        file_hashes = manifest.get("file_hashes_sha256", {})
        for fname, expected_hash in file_hashes.items():
            f_path = (manifest_path.parent / fname).resolve()
            if not f_path.exists():
                return EvidenceIntegrityResponse(
                    evidence_id=ev.id,
                    verified=False,
                    message=f"Missing evidence file: {fname}",
                    stored_checksum=ev.checksum,
                )
            h = hashlib.sha256()
            with f_path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    h.update(chunk)
            if h.hexdigest() != expected_hash:
                return EvidenceIntegrityResponse(
                    evidence_id=ev.id,
                    verified=False,
                    message=f"Tampered evidence file detected: {fname}",
                    stored_checksum=ev.checksum,
                )

        bundle_hash = manifest.get("bundle_checksum_sha256", "")
        if bundle_hash != ev.checksum:
            return EvidenceIntegrityResponse(
                evidence_id=ev.id,
                verified=False,
                message="Manifest checksum does not match database checksum.",
                stored_checksum=ev.checksum,
            )

        return EvidenceIntegrityResponse(
            evidence_id=ev.id,
            verified=True,
            message="All evidence artifacts verified against SHA-256 checksum.",
            stored_checksum=ev.checksum,
        )
