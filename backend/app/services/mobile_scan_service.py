"""Mobile camera frame AI scanning service using ai_engine VehicleDetector + ANPR."""

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import sys
import tempfile
import threading
import time
from typing import List, Optional
import uuid

import cv2
from fastapi import HTTPException, status
import numpy as np
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import PROJECT_ROOT, get_settings
from app.models import (
    Camera,
    Detection,
    Evidence,
    Notification,
    SystemSetting,
    User,
    Vehicle,
    VehiclePlate,
    Violation,
)
from app.repositories.camera_repository import CameraRepository
from app.repositories.vehicle_repository import VehicleRepository
from app.schemas.mobile_scan import (
    MobileFrameScanResponse,
    NormalizedBox,
    ScannedVehicleDetection,
    VideoAnalyzeResponse,
    VideoFrameEvent,
)
from app.schemas.violations import ViolationDetailResponse
from app.services.audit_service import AuditService
from app.services.challan_pdf import compute_fine_inr
from app.services.live_stream_relay import LiveFrameSnapshot, live_stream_relay
from app.services.watchlist_service import WatchlistService, normalize_plate_key
from app.services.websocket_manager import ws_alert_manager

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_engine.core.device import select_inference_device  # noqa: E402
from ai_engine.evidence.packager import EvidencePackageRequest, EvidencePackager  # noqa: E402
from ai_engine.number_plate.anpr_pipeline import ANPRPipeline  # noqa: E402
from ai_engine.vehicle_detection.base import BaseVehicleDetector  # noqa: E402
from ai_engine.vehicle_detection.rider_rules import assess_triple_riding  # noqa: E402
from ai_engine.vehicle_detection.yolo_detector import YOLOVehicleDetector  # noqa: E402

logger = logging.getLogger(__name__)

_cached_detector: Optional[BaseVehicleDetector] = None
_cached_anpr: Optional[ANPRPipeline] = None
_cooldown_lock = threading.Lock()
_recent_plate_timestamps: dict[tuple[str, str], datetime] = {}


def get_mobile_ai_components() -> tuple[BaseVehicleDetector, ANPRPipeline]:
    """Lazily initialize singleton YOLO + ANPR components for Apple Silicon M2."""
    global _cached_detector, _cached_anpr
    if _cached_detector is None:
        weights_path = str(PROJECT_ROOT / "yolov8n.pt")
        if not Path(weights_path).exists():
            weights_path = "yolov8n.pt"
        _cached_detector = YOLOVehicleDetector(
            weights_path=weights_path,
            confidence_threshold=0.40,
            inference_width=640,
            device_preference="auto",
        )
    if _cached_anpr is None:
        _cached_anpr = ANPRPipeline(confidence_threshold=0.65)
    return _cached_detector, _cached_anpr


def _render_annotated_jpeg(
    frame: np.ndarray,
    camera_code: str,
    results: list,
) -> bytes:
    """Draw detection boxes and OCR plate tags for live control room monitoring."""
    annotated = frame.copy()
    for det, anpr_res, triple_res in results:
        x1, y1, x2, y2 = det.bbox.as_int_tuple()
        color = (
            (239, 68, 68)
            if triple_res.is_triple_riding
            else ((34, 197, 94) if not anpr_res.needs_manual_review else (245, 158, 11))
        )
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        tag = det.vehicle_class.value.upper()
        if anpr_res.normalized_plate:
            tag = f"{tag} | {anpr_res.normalized_plate}"
        if triple_res.is_triple_riding:
            tag = f"{tag} | TRIPLE RIDING ({triple_res.rider_count})"
        cv2.putText(
            annotated,
            tag,
            (x1, max(26, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2,
            cv2.LINE_AA,
        )

    ts = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    cv2.rectangle(annotated, (0, 0), (annotated.shape[1], 28), (6, 27, 58), -1)
    cv2.putText(
        annotated,
        f"LIVE MOBILE | {camera_code} | {ts} | VEHICLES: {len(results)}",
        (10, 19),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    ok, buf = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return buf.tobytes() if ok else b""


def _save_vehicle_capture_jpegs(
    frame: np.ndarray,
    bbox,
    plate_crop: Optional[np.ndarray],
    plate_text: str,
    captured_at: datetime,
) -> Optional[str]:
    """Save compact vehicle crop (and optional plate crop) JPEG and return relative path."""
    base_dir = get_settings().resolved_evidence_path.resolve()
    date_folder = captured_at.strftime("%Y-%m-%d")
    target_dir = base_dir / "vehicles" / date_folder
    target_dir.mkdir(parents=True, exist_ok=True)

    h, w = frame.shape[:2]
    x1, y1, x2, y2 = bbox.as_int_tuple()
    bw = max(1, x2 - x1)
    bh = max(1, y2 - y1)
    pad_x = int(bw * 0.15)
    pad_y = int(bh * 0.15)
    cx1 = max(0, x1 - pad_x)
    cy1 = max(0, y1 - pad_y)
    cx2 = min(w, x2 + pad_x)
    cy2 = min(h, y2 + pad_y)

    crop = frame[cy1:cy2, cx1:cx2] if (cx2 > cx1 and cy2 > cy1) else frame
    if crop.shape[1] > 960:
        scale = 960.0 / float(crop.shape[1])
        crop = cv2.resize(
            crop,
            (960, max(1, int(crop.shape[0] * scale))),
            interpolation=cv2.INTER_AREA,
        )

    safe_plate = "".join(ch for ch in plate_text.upper() if ch.isalnum())[:16] or "PLATE"
    prefix = f"{safe_plate}_{uuid.uuid4().hex[:8]}"
    rel_vehicle = Path("vehicles") / date_folder / f"{prefix}_vehicle.jpg"
    abs_vehicle = (base_dir / rel_vehicle).resolve()
    if not abs_vehicle.is_relative_to(base_dir):
        return None

    ok, enc = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        return None
    abs_vehicle.write_bytes(enc.tobytes())

    if plate_crop is not None and plate_crop.size > 0:
        abs_plate = (base_dir / "vehicles" / date_folder / f"{prefix}_plate.jpg").resolve()
        if abs_plate.is_relative_to(base_dir):
            ok_p, enc_p = cv2.imencode(".jpg", plate_crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if ok_p:
                abs_plate.write_bytes(enc_p.tobytes())

    return rel_vehicle.as_posix()


class MobileScanService:
    """Processes JPEG frames uploaded from the field officer's phone camera."""

    def __init__(
        self,
        session: AsyncSession,
        detector: Optional[BaseVehicleDetector] = None,
        anpr: Optional[ANPRPipeline] = None,
    ) -> None:
        self.session = session
        self.camera_repo = CameraRepository(session)
        self.vehicle_repo = VehicleRepository(session)
        self.audit = AuditService(session)
        self._detector_override = detector
        self._anpr_override = anpr

    async def _get_or_create_mobile_camera(
        self,
        camera_code: str,
        *,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        location_label: Optional[str] = None,
        actor: Optional[User] = None,
    ) -> Camera:
        normalized_code = camera_code.strip().upper()
        existing = await self.camera_repo.get_by_code(normalized_code)
        if existing is not None:
            if latitude is not None and longitude is not None:
                existing.latitude = latitude
                existing.longitude = longitude
            if location_label and location_label.strip():
                existing.location = location_label.strip()[:255]
            return existing

        label = (
            location_label.strip()[:255]
            if location_label and location_label.strip()
            else (
                f"Mobile Unit ({actor.full_name})"
                if actor is not None
                else "Field Officer Mobile Unit (Jaipur)"
            )
        )
        cam = Camera(
            code=normalized_code,
            name=f"Mobile • {normalized_code}",
            location=label,
            city="Jaipur",
            state="Rajasthan",
            latitude=latitude,
            longitude=longitude,
            source_type="webcam",
            status="active",
            fps_target=1,
            resolution_width=1280,
            resolution_height=720,
            last_heartbeat_at=datetime.now(timezone.utc),
            is_active=True,
        )
        self.session.add(cam)
        await self.session.flush()
        return cam

    async def _get_cooldown_seconds(self, override: Optional[int] = None) -> int:
        if override is not None:
            return max(0, override)
        row = (
            await self.session.execute(
                select(SystemSetting).where(SystemSetting.key == "scan.cooldown_seconds")
            )
        ).scalar_one_or_none()
        if row and isinstance(row.value, dict):
            try:
                return max(0, int(row.value.get("seconds", 30)))
            except (TypeError, ValueError):
                return 30
        return 30

    @staticmethod
    def _is_within_cooldown(
        camera_id: uuid.UUID,
        plate_key: str,
        now: datetime,
        cooldown_seconds: int,
    ) -> bool:
        if cooldown_seconds <= 0 or not plate_key:
            return False
        cache_key = (str(camera_id), plate_key)
        with _cooldown_lock:
            prev = _recent_plate_timestamps.get(cache_key)
            if prev is not None and (now - prev) < timedelta(seconds=cooldown_seconds):
                return True
            _recent_plate_timestamps[cache_key] = now
            return False

    async def _count_vehicle_violations(
        self, vehicle_id: Optional[uuid.UUID]
    ) -> int:
        if vehicle_id is None:
            return 0
        count = (
            await self.session.execute(
                select(func.count(Violation.id)).where(
                    Violation.vehicle_id == vehicle_id
                )
            )
        ).scalar_one()
        return int(count or 0)

    async def _notify_active_users(
        self,
        *,
        title: str,
        message: str,
        severity: str,
        camera_id: uuid.UUID,
        violation_id: Optional[uuid.UUID] = None,
    ) -> None:
        users = (
            (await self.session.execute(select(User).where(User.is_active == True)))  # noqa: E712
            .scalars()
            .all()
        )
        for u in users:
            self.session.add(
                Notification(
                    user_id=u.id,
                    violation_id=violation_id,
                    camera_id=camera_id,
                    title=title,
                    message=message,
                    severity=severity,
                )
            )

    async def _persist_mobile_violation(
        self,
        *,
        camera: Camera,
        frame: np.ndarray,
        bbox,
        plate_crop: Optional[np.ndarray],
        violation_type: str,
        confidence: float,
        vehicle: Optional[Vehicle],
        plate_row: Optional[VehiclePlate],
        plate_text: Optional[str],
        model_version: str,
        now: datetime,
        actor: User,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        location_label: Optional[str] = None,
        notes: Optional[str] = None,
        review_status: str = "pending",
    ) -> tuple[uuid.UUID, str]:
        ref_code = f"JPR-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
        tracking_id = f"MOB-{uuid.uuid4().hex[:8].upper()}"
        packager = EvidencePackager(
            base_path=get_settings().resolved_evidence_path,
            save_video_clips=False,
        )
        pkg = await asyncio.to_thread(
            packager.create_package,
            EvidencePackageRequest(
                violation_ref=ref_code,
                camera_id=camera.code,
                violation_type=violation_type,
                detected_at=now,
                confidence=confidence,
                ai_model_version=model_version,
                tracking_id=tracking_id,
                original_frame=frame,
                vehicle_bbox=bbox,
                plate_crop=plate_crop,
                review_status=review_status,
                plate_text=plate_text,
            ),
        )
        past_count = await self._count_vehicle_violations(vehicle.id if vehicle else None)
        fine_inr = compute_fine_inr(violation_type, prior_violations=past_count)
        metadata: dict = {
            "source": "mobile_scanner",
            "past_violation_count": past_count,
            "fine_amount_inr": fine_inr,
        }
        if latitude is not None and longitude is not None:
            metadata["latitude"] = latitude
            metadata["longitude"] = longitude
        if location_label:
            metadata["location_label"] = location_label.strip()
        if notes:
            metadata["officer_notes"] = notes.strip()

        violation = Violation(
            reference_code=ref_code,
            camera_id=camera.id,
            vehicle_id=vehicle.id if vehicle else None,
            plate_id=plate_row.id if plate_row else None,
            tracking_id=tracking_id,
            violation_type=violation_type,
            detected_at=now,
            confidence=confidence,
            review_status=review_status,
            challan_status="not_issued",
            is_demo_data=False,
            metadata_json=metadata,
        )
        self.session.add(violation)
        await self.session.flush()

        retention_until = now + timedelta(days=get_settings().EVIDENCE_RETENTION_DAYS)
        ev = Evidence(
            violation_id=violation.id,
            original_image_path=pkg.original_image_path,
            annotated_image_path=pkg.annotated_image_path,
            vehicle_crop_path=pkg.vehicle_crop_path,
            plate_image_path=pkg.plate_image_path,
            checksum=pkg.checksum,
            model_version=model_version,
            retention_until=retention_until,
        )
        self.session.add(ev)
        await self.session.flush()
        violation.evidence_id = ev.id

        await self._notify_active_users(
            title=f"Mobile Alert: {violation_type.replace('_', ' ').title()}",
            message=f"{camera.name}: {plate_text or 'Plate pending'} ({ref_code})",
            severity="alert",
            camera_id=camera.id,
            violation_id=violation.id,
        )
        self.audit.record(
            action="mobile_scan.violation",
            resource_type="violation",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(violation.id),
            details={"reference_code": ref_code, "type": violation_type},
        )
        return violation.id, ref_code

    @staticmethod
    def _run_inference_sync(
        image_bytes: bytes,
        camera_code: str,
        detector: BaseVehicleDetector,
        anpr: ANPRPipeline,
    ) -> tuple[np.ndarray, int, int, float, list, bytes]:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None or frame.size == 0:
            raise ValueError("Invalid or corrupted image file.")

        height, width = frame.shape[:2]
        start = time.perf_counter()
        if hasattr(detector, "detect_vehicles_and_persons"):
            detections, person_boxes = detector.detect_vehicles_and_persons(frame)
        else:
            detections, person_boxes = detector.detect(frame), []
        results = []
        for det in detections:
            anpr_res = anpr.recognize_vehicle_plate(frame, det.bbox)
            triple_res = assess_triple_riding(det.vehicle_class, det.bbox, person_boxes)
            results.append((det, anpr_res, triple_res))
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        annotated_jpeg = _render_annotated_jpeg(frame, camera_code, results)
        return frame, width, height, elapsed_ms, results, annotated_jpeg

    async def scan_frame(
        self,
        *,
        image_bytes: bytes,
        camera_code: str,
        save_records: bool,
        actor: User,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        location_label: Optional[str] = None,
        cooldown_seconds: Optional[int] = None,
    ) -> MobileFrameScanResponse:
        """Decode phone frame, detect vehicles + plates + triple riding, check watchlist & persist."""
        if not image_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image is empty.",
            )
        if len(image_bytes) > 10 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Image exceeds 10 MB upload limit.",
            )

        detector, anpr = (
            (self._detector_override, self._anpr_override)
            if (self._detector_override is not None and self._anpr_override is not None)
            else get_mobile_ai_components()
        )

        try:
            frame, width, height, elapsed_ms, raw_results, annotated_jpeg = (
                await asyncio.to_thread(
                    self._run_inference_sync,
                    image_bytes,
                    camera_code.strip().upper(),
                    detector,
                    anpr,
                )
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        except Exception as exc:
            logger.exception("Mobile frame AI inference failed")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"AI scanner unavailable: {exc}",
            ) from exc

        camera = await self._get_or_create_mobile_camera(
            camera_code,
            latitude=latitude,
            longitude=longitude,
            location_label=location_label,
            actor=actor,
        )
        now = datetime.now(timezone.utc)
        camera.last_heartbeat_at = now
        camera.status = "active"
        camera.resolution_width = width
        camera.resolution_height = height

        effective_cooldown = await self._get_cooldown_seconds(cooldown_seconds)
        watchlist_svc = WatchlistService(self.session)
        output_items: List[ScannedVehicleDetection] = []
        plates_found = 0
        created_violations: list[tuple[uuid.UUID, str, str, Optional[str]]] = []
        watchlist_alerts: list[dict] = []

        for det, anpr_res, triple_res in raw_results:
            saved_vehicle_id: Optional[uuid.UUID] = None
            saved_plate_id: Optional[uuid.UUID] = None
            auto_violation_id: Optional[uuid.UUID] = None
            photo_saved = False
            dedup_cooldown = False
            past_violation_count = 0
            watchlist_hit = False
            watchlist_category: Optional[str] = None
            watchlist_reason: Optional[str] = None

            if anpr_res.normalized_plate:
                plates_found += 1
                wl = await watchlist_svc.record_hit_if_matched(
                    anpr_res.normalized_plate, now
                )
                if wl is not None:
                    watchlist_hit = True
                    watchlist_category = wl.category
                    watchlist_reason = wl.reason
                    await self._notify_active_users(
                        title=f"WATCHLIST HIT ({wl.category.upper()}): {wl.registration_number}",
                        message=f"{camera.name}: {wl.reason}",
                        severity="critical",
                        camera_id=camera.id,
                    )
                    watchlist_alerts.append(
                        {
                            "camera_id": str(camera.id),
                            "camera_code": camera.code,
                            "registration_number": wl.registration_number,
                            "category": wl.category,
                            "reason": wl.reason,
                            "severity": wl.severity,
                            "detected_at": now.isoformat(),
                        }
                    )

            if save_records:
                plate_key = normalize_plate_key(anpr_res.normalized_plate)
                dedup_cooldown = (
                    bool(plate_key)
                    and not triple_res.is_triple_riding
                    and not watchlist_hit
                    and self._is_within_cooldown(
                        camera.id, plate_key, now, effective_cooldown
                    )
                )

                vehicle: Optional[Vehicle] = None
                if anpr_res.normalized_plate and not anpr_res.needs_manual_review:
                    vehicle = await self.vehicle_repo.get_by_registration(
                        anpr_res.normalized_plate
                    )
                    if vehicle is None:
                        vehicle = Vehicle(
                            registration_number=anpr_res.normalized_plate,
                            vehicle_type=det.vehicle_class.value,
                            first_detected_at=now,
                            last_detected_at=now,
                            total_detections=1,
                        )
                        self.session.add(vehicle)
                        await self.session.flush()
                    elif not dedup_cooldown:
                        vehicle.last_detected_at = now
                        vehicle.total_detections += 1
                    saved_vehicle_id = vehicle.id
                    past_violation_count = await self._count_vehicle_violations(vehicle.id)

                plate_row: Optional[VehiclePlate] = None
                if not dedup_cooldown:
                    self.session.add(
                        Detection(
                            camera_id=camera.id,
                            vehicle_id=saved_vehicle_id,
                            tracking_id=f"MOB-{uuid.uuid4().hex[:8].upper()}",
                            detection_type="vehicle",
                            label=det.vehicle_class.value,
                            confidence=det.confidence,
                            bounding_box=det.bbox.as_dict(),
                            detected_at=now,
                        )
                    )

                    if anpr_res.raw_text or anpr_res.normalized_plate:
                        capture_path = await asyncio.to_thread(
                            _save_vehicle_capture_jpegs,
                            frame,
                            det.bbox,
                            anpr_res.original_plate_crop,
                            anpr_res.normalized_plate or anpr_res.raw_text,
                            now,
                        )
                        plate_row = VehiclePlate(
                            vehicle_id=saved_vehicle_id,
                            camera_id=camera.id,
                            raw_ocr_text=anpr_res.raw_text or anpr_res.normalized_plate,
                            normalized_plate=anpr_res.normalized_plate,
                            ocr_confidence=anpr_res.ocr_confidence,
                            needs_manual_review=anpr_res.needs_manual_review,
                            plate_image_path=capture_path,
                            ocr_engine=anpr_res.ocr_engine,
                            detected_at=now,
                        )
                        self.session.add(plate_row)
                        await self.session.flush()
                        saved_plate_id = plate_row.id
                        photo_saved = bool(capture_path)

                if triple_res.is_triple_riding:
                    v_id, v_ref = await self._persist_mobile_violation(
                        camera=camera,
                        frame=frame,
                        bbox=det.bbox,
                        plate_crop=anpr_res.original_plate_crop,
                        violation_type="triple_riding",
                        confidence=det.confidence,
                        vehicle=vehicle,
                        plate_row=plate_row,
                        plate_text=anpr_res.normalized_plate or None,
                        model_version=getattr(detector, "model_version", "yolov8n"),
                        now=now,
                        actor=actor,
                        latitude=latitude,
                        longitude=longitude,
                        location_label=location_label,
                    )
                    auto_violation_id = v_id
                    created_violations.append(
                        (v_id, v_ref, "triple_riding", anpr_res.normalized_plate or None)
                    )

            norm_box = NormalizedBox(
                x1=max(0.0, min(1.0, det.bbox.x1 / float(width))),
                y1=max(0.0, min(1.0, det.bbox.y1 / float(height))),
                x2=max(0.0, min(1.0, det.bbox.x2 / float(width))),
                y2=max(0.0, min(1.0, det.bbox.y2 / float(height))),
            )
            output_items.append(
                ScannedVehicleDetection(
                    vehicle_type=det.vehicle_class.value,
                    confidence=det.confidence,
                    bbox_normalized=norm_box,
                    raw_ocr_text=anpr_res.raw_text,
                    normalized_plate=anpr_res.normalized_plate,
                    ocr_confidence=anpr_res.ocr_confidence,
                    needs_manual_review=anpr_res.needs_manual_review,
                    format_type=anpr_res.format_type,
                    state_name=anpr_res.state_name,
                    rto_office=anpr_res.rto_office,
                    plate_color_scheme=anpr_res.plate_color_scheme,
                    plate_vehicle_category=anpr_res.plate_vehicle_category,
                    saved_vehicle_id=saved_vehicle_id,
                    saved_plate_id=saved_plate_id,
                    photo_saved=photo_saved,
                    rider_count=triple_res.rider_count,
                    triple_riding_detected=triple_res.is_triple_riding,
                    auto_violation_id=auto_violation_id,
                    watchlist_hit=watchlist_hit,
                    watchlist_category=watchlist_category,
                    watchlist_reason=watchlist_reason,
                    repeat_offender=past_violation_count >= 2,
                    past_violation_count=past_violation_count,
                    deduplicated_cooldown=dedup_cooldown,
                )
            )

        if save_records and output_items:
            self.audit.record(
                action="mobile_scan.frame",
                resource_type="camera",
                actor_id=actor.id,
                actor_email=actor.email,
                resource_id=str(camera.id),
                details={"vehicle_count": len(output_items), "plates_found": plates_found},
            )
        await self.session.commit()

        device = str(getattr(detector, "device", select_inference_device("auto")))

        if annotated_jpeg:
            live_stream_relay.publish(
                LiveFrameSnapshot(
                    camera_id=camera.id,
                    camera_code=camera.code,
                    camera_name=camera.name,
                    jpeg_bytes=annotated_jpeg,
                    vehicle_count=len(output_items),
                    inference_device=device,
                    inference_ms=elapsed_ms,
                    detections=[item.model_dump(mode="json") for item in output_items],
                    updated_at=now,
                )
            )
            await ws_alert_manager.broadcast(
                "mobile_scan.frame",
                {
                    "camera_id": str(camera.id),
                    "camera_code": camera.code,
                    "vehicle_count": len(output_items),
                    "updated_at": now.isoformat(),
                },
            )

        for wl_alert in watchlist_alerts:
            await ws_alert_manager.broadcast("watchlist.alert", wl_alert)
        for v_id, v_ref, v_type, v_plate in created_violations:
            await ws_alert_manager.broadcast(
                "violation.created",
                {
                    "id": str(v_id),
                    "reference_code": v_ref,
                    "camera_id": str(camera.id),
                    "camera_name": camera.name,
                    "violation_type": v_type,
                    "registration_number": v_plate,
                    "review_status": "pending",
                    "detected_at": now.isoformat(),
                },
            )

        msg = (
            f"Detected {len(output_items)} vehicle(s)"
            + (f" ({plates_found} plate candidate(s))." if plates_found else ".")
            if output_items
            else "No vehicles detected in frame."
        )
        if watchlist_alerts:
            msg = f"WATCHLIST ALERT ({watchlist_alerts[0]['registration_number']}) • {msg}"

        return MobileFrameScanResponse(
            camera_id=camera.id,
            frame_width=width,
            frame_height=height,
            inference_device=device,
            inference_ms=elapsed_ms,
            vehicle_count=len(output_items),
            detections=output_items,
            summary_message=msg,
        )

    async def flag_violation(
        self,
        *,
        image_bytes: bytes,
        violation_type: str,
        camera_code: str,
        actor: User,
        registration_number: Optional[str] = None,
        vehicle_type: str = "other",
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        location_label: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> ViolationDetailResponse:
        """Allow a field officer to flag a violation + SHA-256 evidence directly from phone."""
        from app.services.violation_service import ViolationService

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None or frame.size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or corrupted image file.",
            )

        camera = await self._get_or_create_mobile_camera(
            camera_code,
            latitude=latitude,
            longitude=longitude,
            location_label=location_label,
            actor=actor,
        )
        now = datetime.now(timezone.utc)
        camera.last_heartbeat_at = now
        camera.status = "active"

        norm_plate = normalize_plate_key(registration_number or "")
        vehicle: Optional[Vehicle] = None
        plate_row: Optional[VehiclePlate] = None
        if norm_plate:
            vehicle = await self.vehicle_repo.get_by_registration(norm_plate)
            if vehicle is None:
                vehicle = Vehicle(
                    registration_number=norm_plate,
                    vehicle_type=vehicle_type.strip().lower() or "other",
                    first_detected_at=now,
                    last_detected_at=now,
                    total_detections=1,
                )
                self.session.add(vehicle)
                await self.session.flush()
            else:
                vehicle.last_detected_at = now
                vehicle.total_detections += 1

            plate_row = VehiclePlate(
                vehicle_id=vehicle.id,
                camera_id=camera.id,
                raw_ocr_text=norm_plate,
                normalized_plate=norm_plate,
                ocr_confidence=1.0,
                needs_manual_review=False,
                ocr_engine="officer-manual",
                detected_at=now,
            )
            self.session.add(plate_row)
            await self.session.flush()

        v_id, v_ref = await self._persist_mobile_violation(
            camera=camera,
            frame=frame,
            bbox=None,
            plate_crop=None,
            violation_type=violation_type.strip().lower(),
            confidence=0.99,
            vehicle=vehicle,
            plate_row=plate_row,
            plate_text=norm_plate or None,
            model_version="officer-field-flag",
            now=now,
            actor=actor,
            latitude=latitude,
            longitude=longitude,
            location_label=location_label,
            notes=notes,
            review_status="pending",
        )
        await self.session.commit()
        detail = await ViolationService(self.session).get_violation_detail(v_id)
        await ws_alert_manager.broadcast(
            "violation.created",
            {
                "id": str(detail.id),
                "reference_code": v_ref,
                "camera_id": str(camera.id),
                "camera_name": camera.name,
                "violation_type": detail.violation_type,
                "registration_number": detail.registration_number,
                "review_status": detail.review_status,
                "detected_at": detail.detected_at.isoformat(),
            },
        )
        return detail

    async def analyze_video(
        self,
        *,
        video_bytes: bytes,
        filename: str,
        camera_code: str,
        save_records: bool,
        actor: User,
    ) -> VideoAnalyzeResponse:
        """Analyze an uploaded MP4/MOV traffic video (~1 FPS up to 45 frames) without retaining the raw clip."""
        if not video_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded video file is empty.",
            )
        if len(video_bytes) > 100 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Video exceeds 100 MB analysis limit.",
            )

        detector, anpr = (
            (self._detector_override, self._anpr_override)
            if (self._detector_override is not None and self._anpr_override is not None)
            else get_mobile_ai_components()
        )

        suffix = Path(filename or "clip.mp4").suffix or ".mp4"
        temp_path: Optional[Path] = None

        def _scan_video_sync() -> tuple[float, int, float, list]:
            assert temp_path is not None
            cap = cv2.VideoCapture(str(temp_path))
            if not cap.isOpened():
                raise ValueError("Unable to decode uploaded video file.")
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            if fps <= 0:
                fps = 25.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            duration_s = round(total_frames / fps, 2) if total_frames > 0 else 0.0
            stride = max(1, int(round(fps)))

            sampled = 0
            extracted = []
            start_t = time.perf_counter()
            frame_idx = 0
            try:
                while sampled < 45:
                    ok, frm = cap.read()
                    if not ok or frm is None:
                        break
                    if frame_idx % stride == 0:
                        sampled += 1
                        ts_sec = round(frame_idx / fps, 2)
                        if hasattr(detector, "detect_vehicles_and_persons"):
                            dets, p_boxes = detector.detect_vehicles_and_persons(frm)
                        else:
                            dets, p_boxes = detector.detect(frm), []
                        for d in dets:
                            ares = anpr.recognize_vehicle_plate(frm, d.bbox)
                            tres = assess_triple_riding(d.vehicle_class, d.bbox, p_boxes)
                            extracted.append((ts_sec, frm.copy(), d, ares, tres))
                    frame_idx += 1
            finally:
                cap.release()
            elapsed = round((time.perf_counter() - start_t) * 1000.0, 2)
            return duration_s, sampled, elapsed, extracted

        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(video_bytes)
                temp_path = Path(tmp.name)

            duration_s, sampled_frames, elapsed_ms, extracted = await asyncio.to_thread(
                _scan_video_sync
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink(missing_ok=True)

        camera = await self._get_or_create_mobile_camera(camera_code, actor=actor)
        now = datetime.now(timezone.utc)
        camera.last_heartbeat_at = now
        camera.status = "active"

        unique_plates: set[str] = set()
        triple_count = 0
        events: List[VideoFrameEvent] = []
        saved_plate_photos: set[str] = set()

        for ts_sec, frm, det, anpr_res, triple_res in extracted:
            saved_vehicle_id: Optional[uuid.UUID] = None
            plate = anpr_res.normalized_plate or ""
            if plate:
                unique_plates.add(plate)
            if triple_res.is_triple_riding:
                triple_count += 1

            if save_records and plate and not anpr_res.needs_manual_review:
                vehicle = await self.vehicle_repo.get_by_registration(plate)
                if vehicle is None:
                    vehicle = Vehicle(
                        registration_number=plate,
                        vehicle_type=det.vehicle_class.value,
                        first_detected_at=now,
                        last_detected_at=now,
                        total_detections=1,
                    )
                    self.session.add(vehicle)
                    await self.session.flush()
                else:
                    vehicle.last_detected_at = now
                    vehicle.total_detections += 1
                saved_vehicle_id = vehicle.id

                if plate not in saved_plate_photos:
                    saved_plate_photos.add(plate)
                    capture_path = await asyncio.to_thread(
                        _save_vehicle_capture_jpegs,
                        frm,
                        det.bbox,
                        anpr_res.original_plate_crop,
                        plate,
                        now,
                    )
                    self.session.add(
                        VehiclePlate(
                            vehicle_id=vehicle.id,
                            camera_id=camera.id,
                            raw_ocr_text=anpr_res.raw_text or plate,
                            normalized_plate=plate,
                            ocr_confidence=anpr_res.ocr_confidence,
                            needs_manual_review=False,
                            plate_image_path=capture_path,
                            ocr_engine=anpr_res.ocr_engine,
                            detected_at=now,
                        )
                    )

            events.append(
                VideoFrameEvent(
                    timestamp_sec=ts_sec,
                    vehicle_type=det.vehicle_class.value,
                    confidence=det.confidence,
                    normalized_plate=plate,
                    rto_office=anpr_res.rto_office,
                    triple_riding_detected=triple_res.is_triple_riding,
                    saved_vehicle_id=saved_vehicle_id,
                )
            )

        self.audit.record(
            action="mobile_scan.video",
            resource_type="camera",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=str(camera.id),
            details={"filename": filename, "sampled_frames": sampled_frames, "plates": len(unique_plates)},
        )
        await self.session.commit()

        return VideoAnalyzeResponse(
            camera_id=camera.id,
            filename=filename,
            duration_seconds=duration_s,
            sampled_frames=sampled_frames,
            inference_ms=elapsed_ms,
            total_vehicles_detected=len(events),
            unique_plates=sorted(unique_plates),
            triple_riding_count=triple_count,
            events=events,
            summary_message=(
                f"Sampled {sampled_frames} frame(s): {len(events)} vehicle detection(s), "
                f"{len(unique_plates)} unique plate(s)."
            ),
        )
