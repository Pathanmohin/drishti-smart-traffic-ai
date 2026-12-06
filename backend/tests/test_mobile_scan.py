"""Integration tests for mobile camera frame scanning endpoint."""

from datetime import datetime, timezone
from unittest.mock import patch
import uuid

import cv2
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from ai_engine.core.geometry import BoundingBox, VehicleClass
from ai_engine.number_plate.anpr_pipeline import (
    ANPRPipeline,
    BasePlateDetector,
    BasePlateOCR,
    PlateCandidate,
)
from ai_engine.vehicle_detection.base import BaseVehicleDetector, VehicleDetection
from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Camera, Detection, Vehicle, VehiclePlate


class _MockMobileDetector(BaseVehicleDetector):
    device = "mps"

    @property
    def model_version(self) -> str:
        return "mock-mobile-yolo"

    def detect(
        self, frame: np.ndarray, detected_at: datetime | None = None
    ) -> list[VehicleDetection]:
        return [
            VehicleDetection(
                vehicle_class=VehicleClass.CAR,
                raw_label="car",
                confidence=0.94,
                bbox=BoundingBox(60, 50, 260, 200),
                detected_at=detected_at or datetime.now(timezone.utc),
                model_version=self.model_version,
            )
        ]


class _MockPlateDet(BasePlateDetector):
    def detect_plates(self, vehicle_crop: np.ndarray) -> list[PlateCandidate]:
        h, w = vehicle_crop.shape[:2]
        return [PlateCandidate(BoundingBox(w * 0.2, h * 0.6, w * 0.8, h * 0.9), 0.90)]


class _MockOCR(BasePlateOCR):
    def __init__(self, plate_text: str) -> None:
        self._plate_text = plate_text

    @property
    def engine_name(self) -> str:
        return "mock-ocr"

    def read_text(self, plate_image: np.ndarray) -> tuple[str, float]:
        return self._plate_text, 0.92


@pytest.mark.asyncio
async def test_mobile_scan_frame_endpoint() -> None:
    """Uploading a JPEG from mobile should return normalized boxes and save records."""
    cam_code = f"JPR-MOB-{uuid.uuid4().hex[:6].upper()}"
    plate_num = f"RJ14EF{uuid.uuid4().int % 9000 + 1000}"

    img = np.full((240, 320, 3), 160, dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", img)
    assert ok is True
    jpeg_bytes = encoded.tobytes()

    camera_id: uuid.UUID | None = None
    vehicle_id: uuid.UUID | None = None
    capture_paths_to_delete: list[str] = []

    mock_anpr = ANPRPipeline(
        plate_detector=_MockPlateDet(),
        ocr_engine=_MockOCR(plate_num),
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

            with patch(
                "app.services.mobile_scan_service.get_mobile_ai_components",
                return_value=(_MockMobileDetector(), mock_anpr),
            ):
                resp = await client.post(
                    "/api/v1/mobile-scan/frame",
                    headers=headers,
                    files={"file": ("scan.jpg", jpeg_bytes, "image/jpeg")},
                    data={"camera_code": cam_code, "save_records": "true"},
                )

            assert resp.status_code == 200
            data = resp.json()
            camera_id = uuid.UUID(data["camera_id"])
            assert data["frame_width"] == 320
            assert data["frame_height"] == 240
            assert data["vehicle_count"] == 1
            det = data["detections"][0]
            assert det["vehicle_type"] == "car"
            assert det["normalized_plate"] == plate_num
            assert det["state_name"] == "Rajasthan"
            assert "Jaipur" in (det["rto_office"] or "")
            assert det["photo_saved"] is True
            assert det["saved_plate_id"] is not None
            assert 0.0 <= det["bbox_normalized"]["x1"] < det["bbox_normalized"]["x2"] <= 1.0
            vehicle_id = uuid.UUID(det["saved_vehicle_id"])
            saved_plate_id = det["saved_plate_id"]

            # Verify live frame relay & telemetry endpoints for Web Admin Live Monitoring
            latest_resp = await client.get("/api/v1/mobile-scan/latest", headers=headers)
            assert latest_resp.status_code == 200
            assert any(item["camera_id"] == str(camera_id) for item in latest_resp.json())

            frame_resp = await client.get(
                f"/api/v1/cameras/{camera_id}/live-frame", headers=headers
            )
            assert frame_resp.status_code == 200
            assert frame_resp.headers["content-type"] == "image/jpeg"

            # Verify captured vehicle & plate photos are linked and downloadable
            veh_list_resp = await client.get(
                f"/api/v1/vehicles?registration_number={plate_num}",
                headers=headers,
            )
            assert veh_list_resp.status_code == 200
            veh_items = veh_list_resp.json()["items"]
            assert any(v["id"] == str(vehicle_id) and v["has_photo"] is True for v in veh_items)

            veh_detail = await client.get(
                f"/api/v1/vehicles/{vehicle_id}", headers=headers
            )
            assert veh_detail.status_code == 200
            plates = veh_detail.json()["plates"]
            assert len(plates) == 1 and plates[0]["has_photo"] is True
            if plates[0]["plate_image_path"]:
                capture_paths_to_delete.append(plates[0]["plate_image_path"])

            veh_photo_resp = await client.get(
                f"/api/v1/vehicles/{vehicle_id}/photo", headers=headers
            )
            assert veh_photo_resp.status_code == 200
            assert veh_photo_resp.headers["content-type"] == "image/jpeg"
            assert len(veh_photo_resp.content) > 100

            plate_photo_resp = await client.get(
                f"/api/v1/vehicles/plates/{saved_plate_id}/photo?kind=plate",
                headers=headers,
            )
            assert plate_photo_resp.status_code == 200
            assert plate_photo_resp.headers["content-type"] == "image/jpeg"
    finally:
        base_dir = get_settings().resolved_evidence_path.resolve()
        for rel in capture_paths_to_delete:
            for variant in (rel, rel.replace("_vehicle.jpg", "_plate.jpg")):
                p = (base_dir / variant).resolve()
                if p.is_relative_to(base_dir) and p.is_file():
                    p.unlink(missing_ok=True)
        async with AsyncSessionLocal() as cleanup:
            if camera_id is not None:
                await cleanup.execute(
                    delete(VehiclePlate).where(VehiclePlate.camera_id == camera_id)
                )
                await cleanup.execute(
                    delete(Detection).where(Detection.camera_id == camera_id)
                )
                await cleanup.execute(
                    delete(AuditLog).where(AuditLog.resource_id == str(camera_id))
                )
                await cleanup.execute(delete(Camera).where(Camera.id == camera_id))
            if vehicle_id is not None:
                await cleanup.execute(delete(Vehicle).where(Vehicle.id == vehicle_id))
            await cleanup.commit()
