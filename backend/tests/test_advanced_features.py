"""Integration tests for watchlist alerts, triple-riding, flag-violation, video analyzer, public portal & storage stats."""

from datetime import datetime, timezone
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch
import uuid

import cv2
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Camera,
    Detection,
    Evidence,
    Notification,
    Vehicle,
    VehiclePlate,
    Violation,
    ViolationReview,
)

from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.number_plate.anpr_pipeline import (
    ANPRPipeline,
    BasePlateDetector,
    BasePlateOCR,
    PlateCandidate,
)
from ai_engine.vehicle_detection.base import BaseVehicleDetector, VehicleDetection


class _TripleRidingMockDetector(BaseVehicleDetector):
    device = "mps"
    model_version = "mock-triple-yolo"

    def detect(
        self, frame: np.ndarray, detected_at: datetime | None = None
    ) -> list[VehicleDetection]:
        return [
            VehicleDetection(
                vehicle_class=VehicleClass.MOTORCYCLE,
                raw_label="motorcycle",
                confidence=0.95,
                bbox=BoundingBox(80, 120, 240, 220),
                detected_at=detected_at or datetime.now(timezone.utc),
                model_version=self.model_version,
            )
        ]

    def detect_vehicles_and_persons(
        self, frame: np.ndarray, detected_at: datetime | None = None
    ) -> tuple[list[VehicleDetection], list[BoundingBox]]:
        return self.detect(frame, detected_at=detected_at), [
            BoundingBox(95, 60, 135, 190),
            BoundingBox(135, 65, 175, 195),
            BoundingBox(175, 70, 215, 200),
        ]


class _PlateDet(BasePlateDetector):
    def detect_plates(self, vehicle_crop: np.ndarray) -> list[PlateCandidate]:
        h, w = vehicle_crop.shape[:2]
        return [PlateCandidate(BoundingBox(w * 0.2, h * 0.6, w * 0.8, h * 0.9), 0.91)]


class _PlateOCR(BasePlateOCR):
    def __init__(self, text: str) -> None:
        self._text = text

    @property
    def engine_name(self) -> str:
        return "mock-ocr"

    def read_text(self, plate_image: np.ndarray) -> tuple[str, float]:
        return self._text, 0.93


def _make_sample_jpeg() -> bytes:
    img = np.full((260, 340, 3), 150, dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok is True
    return buf.tobytes()


def _make_sample_mp4() -> bytes:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
        path = Path(tmp.name)
    try:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(path), fourcc, 2.0, (340, 260))
        frm = np.full((260, 340, 3), 130, dtype=np.uint8)
        for _ in range(4):
            writer.write(frm)
        writer.release()
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_watchlist_triple_riding_flag_video_public_and_storage() -> None:
    """Exercise all Phase 6+ enforcement, watchlist, video, citizen portal, and storage endpoints."""
    cam_code = f"MOB-ADV-{uuid.uuid4().hex[:6].upper()}"
    plate_num = f"RJ14TR{uuid.uuid4().int % 9000 + 1000}"
    jpeg_bytes = _make_sample_jpeg()
    mp4_bytes = _make_sample_mp4()

    created_camera_ids: list[uuid.UUID] = []
    created_vehicle_ids: list[uuid.UUID] = []
    created_violation_ids: list[uuid.UUID] = []
    evidence_paths_to_clean: list[str] = []
    watchlist_entry_id: str | None = None

    mock_anpr = ANPRPipeline(
        plate_detector=_PlateDet(),
        ocr_engine=_PlateOCR(plate_num),
        confidence_threshold=0.65,
    )

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": "admin@smarttraffic.dev", "password": "ChangeMe@Jaipur2026"},
            )
            assert login.status_code == 200
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            # 1. Watchlist Add & List
            wl_resp = await client.post(
                "/api/v1/watchlist",
                headers=headers,
                json={
                    "registration_number": plate_num,
                    "category": "stolen",
                    "reason": "Stolen test two-wheeler alert",
                    "severity": "critical",
                },
            )
            assert wl_resp.status_code == 201
            watchlist_entry_id = wl_resp.json()["id"]

            # 2. Live scan triggers watchlist hit + auto triple_riding violation + photo save
            with patch(
                "app.services.mobile_scan_service.get_mobile_ai_components",
                return_value=(_TripleRidingMockDetector(), mock_anpr),
            ):
                scan_resp = await client.post(
                    "/api/v1/mobile-scan/frame",
                    headers=headers,
                    files={"file": ("bike.jpg", jpeg_bytes, "image/jpeg")},
                    data={
                        "camera_code": cam_code,
                        "save_records": "true",
                        "latitude": "26.9124",
                        "longitude": "75.7873",
                        "location_label": "MI Road Junction, Jaipur",
                        "cooldown_seconds": "0",
                    },
                )
            assert scan_resp.status_code == 200
            scan_data = scan_resp.json()
            created_camera_ids.append(uuid.UUID(scan_data["camera_id"]))
            det = scan_data["detections"][0]
            assert det["triple_riding_detected"] is True
            assert det["rider_count"] == 3
            assert det["watchlist_hit"] is True
            assert det["watchlist_category"] == "stolen"
            assert det["auto_violation_id"] is not None
            created_vehicle_ids.append(uuid.UUID(det["saved_vehicle_id"]))
            auto_viol_id = uuid.UUID(det["auto_violation_id"])
            created_violation_ids.append(auto_viol_id)

            # 3. Download official E-Challan PDF for auto violation
            pdf_resp = await client.get(
                f"/api/v1/violations/{auto_viol_id}/challan-pdf", headers=headers
            )
            assert pdf_resp.status_code == 200
            assert pdf_resp.headers["content-type"] == "application/pdf"
            assert pdf_resp.content.startswith(b"%PDF-1.4")

            # 4. Manual 1-tap flag violation from mobile camera
            flag_resp = await client.post(
                "/api/v1/mobile-scan/flag-violation",
                headers=headers,
                files={"file": ("flag.jpg", jpeg_bytes, "image/jpeg")},
                data={
                    "violation_type": "no_helmet",
                    "camera_code": cam_code,
                    "registration_number": plate_num,
                    "vehicle_type": "motorcycle",
                    "latitude": "26.9150",
                    "longitude": "75.7900",
                    "location_label": "Ajmeri Gate, Jaipur",
                    "notes": "Rider without helmet observed in field",
                },
            )
            assert flag_resp.status_code == 201
            flag_data = flag_resp.json()
            created_violation_ids.append(uuid.UUID(flag_data["id"]))
            if flag_data.get("evidence"):
                evidence_paths_to_clean.append(flag_data["evidence"]["original_image_path"])

            # 5. Public Citizen Portal Lookup, Appeal & PDF download (no Auth headers)
            pub_resp = await client.get(
                f"/api/v1/public/challans?registration_number={plate_num}"
            )
            assert pub_resp.status_code == 200
            pub_items = pub_resp.json()
            assert len(pub_items) >= 2
            ref_code = pub_items[0]["reference_code"]

            appeal_resp = await client.post(
                f"/api/v1/public/challans/{ref_code}/appeal",
                json={
                    "registration_number": plate_num,
                    "reason": "Helmet strap was covered by scarf in shade",
                    "contact": "9829000000",
                },
            )
            assert appeal_resp.status_code == 200
            assert appeal_resp.json()["review_status"] == "appealed"
            assert appeal_resp.json()["appeal_status"] == "submitted"

            pub_pdf = await client.get(
                f"/api/v1/public/challans/{ref_code}/pdf?registration_number={plate_num}"
            )
            assert pub_pdf.status_code == 200
            assert pub_pdf.content.startswith(b"%PDF-1.4")

            # 6. Video Clip Analyzer
            with patch(
                "app.services.mobile_scan_service.get_mobile_ai_components",
                return_value=(_TripleRidingMockDetector(), mock_anpr),
            ):
                vid_resp = await client.post(
                    "/api/v1/mobile-scan/analyze-video",
                    headers=headers,
                    files={"file": ("clip.mp4", mp4_bytes, "video/mp4")},
                    data={"camera_code": cam_code, "save_records": "true"},
                )
            assert vid_resp.status_code == 200
            vid_data = vid_resp.json()
            assert vid_data["sampled_frames"] >= 1
            assert plate_num in vid_data["unique_plates"]

            # 7. Storage Stats & Delete Watchlist
            st_resp = await client.get("/api/v1/admin/storage/stats", headers=headers)
            assert st_resp.status_code == 200
            assert "total_mb" in st_resp.json()

            del_wl = await client.delete(
                f"/api/v1/watchlist/{watchlist_entry_id}", headers=headers
            )
            assert del_wl.status_code == 204
            watchlist_entry_id = None
    finally:
        base_dir = get_settings().resolved_evidence_path.resolve()
        for rel in evidence_paths_to_clean:
            p = (base_dir / rel).resolve()
            if p.is_relative_to(base_dir):
                shutil.rmtree(p.parent, ignore_errors=True)
        async with AsyncSessionLocal() as cleanup:
            # Find any evidence directories created by auto violation before deleting rows
            if created_violation_ids:
                ev_rows = (
                    await cleanup.execute(
                        select(Evidence).where(Evidence.violation_id.in_(created_violation_ids))
                    )
                ).scalars().all()
                for ev in ev_rows:
                    p = (base_dir / ev.original_image_path).resolve()
                    if p.is_relative_to(base_dir):
                        shutil.rmtree(p.parent, ignore_errors=True)
                await cleanup.execute(
                    delete(Notification).where(Notification.violation_id.in_(created_violation_ids))
                )
                await cleanup.execute(
                    delete(ViolationReview).where(ViolationReview.violation_id.in_(created_violation_ids))
                )
                await cleanup.execute(
                    delete(Violation).where(Violation.id.in_(created_violation_ids))
                )
            if created_camera_ids:
                pl_rows = (
                    await cleanup.execute(
                        select(VehiclePlate).where(VehiclePlate.camera_id.in_(created_camera_ids))
                    )
                ).scalars().all()
                for pl in pl_rows:
                    if pl.plate_image_path:
                        for variant in (pl.plate_image_path, pl.plate_image_path.replace("_vehicle.jpg", "_plate.jpg")):
                            fp = (base_dir / variant).resolve()
                            if fp.is_relative_to(base_dir) and fp.is_file():
                                fp.unlink(missing_ok=True)
                await cleanup.execute(
                    delete(Notification).where(Notification.camera_id.in_(created_camera_ids))
                )
                await cleanup.execute(
                    delete(VehiclePlate).where(VehiclePlate.camera_id.in_(created_camera_ids))
                )
                await cleanup.execute(
                    delete(Detection).where(Detection.camera_id.in_(created_camera_ids))
                )
                await cleanup.execute(
                    delete(AuditLog).where(
                        AuditLog.resource_id.in_([str(cid) for cid in created_camera_ids])
                    )
                )
                await cleanup.execute(delete(Camera).where(Camera.id.in_(created_camera_ids)))
            if created_vehicle_ids:
                await cleanup.execute(delete(Vehicle).where(Vehicle.id.in_(created_vehicle_ids)))
            await cleanup.commit()
