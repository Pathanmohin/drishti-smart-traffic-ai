"""Integration tests for vehicle detection ingestion, deduplication, and ANPR search."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.database.session import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Camera, Detection, Vehicle, VehiclePlate


@pytest.mark.asyncio
async def test_vehicle_detection_deduplication_and_plate_search() -> None:
    """Verify tracking_id deduplication, manual-review plate gating, and vehicle search."""
    cam_code = f"JPR-VEH-{uuid.uuid4().hex[:6].upper()}"
    plate_num = f"RJ14T{uuid.uuid4().hex[:2].upper()}42"
    # Ensure valid format 2letters+2digits+1..3letters+4digits -> RJ14AB1234
    plate_num = f"RJ14AB{uuid.uuid4().int % 9000 + 1000}"
    track_id = f"TRK-{uuid.uuid4().hex[:8]}"

    camera_id: uuid.UUID | None = None
    vehicle_id: uuid.UUID | None = None

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            login_resp = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "admin@smarttraffic.dev",
                    "password": "ChangeMe@Jaipur2026",
                },
            )
            assert login_resp.status_code == 200
            headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

            cam_resp = await client.post(
                "/api/v1/cameras",
                headers=headers,
                json={
                    "code": cam_code,
                    "name": "Tonk Road Cam",
                    "location": "Tonk Road, Jaipur",
                    "source_type": "file",
                },
            )
            assert cam_resp.status_code == 201
            camera_id = uuid.UUID(cam_resp.json()["id"])

            # 1. Ingest first tracked vehicle detection with confirmed ANPR plate
            ingest_1 = await client.post(
                "/api/v1/vehicles/detections",
                headers=headers,
                json={
                    "camera_id": str(camera_id),
                    "tracking_id": track_id,
                    "vehicle_type": "motorcycle",
                    "confidence": 0.91,
                    "bounding_box": {"x1": 100, "y1": 150, "x2": 220, "y2": 310},
                    "raw_ocr_text": plate_num,
                    "normalized_plate": plate_num,
                    "ocr_confidence": 0.89,
                    "needs_manual_review": False,
                },
            )
            assert ingest_1.status_code == 201
            data_1 = ingest_1.json()
            assert data_1["deduplicated"] is False
            assert data_1["vehicle_id"] is not None
            vehicle_id = uuid.UUID(data_1["vehicle_id"])

            # 2. Re-submit same (camera_id, tracking_id) -> deduplicated=True
            ingest_2 = await client.post(
                "/api/v1/vehicles/detections",
                headers=headers,
                json={
                    "camera_id": str(camera_id),
                    "tracking_id": track_id,
                    "vehicle_type": "motorcycle",
                    "confidence": 0.93,
                    "normalized_plate": plate_num,
                    "ocr_confidence": 0.92,
                    "needs_manual_review": False,
                },
            )
            assert ingest_2.status_code == 201
            assert ingest_2.json()["deduplicated"] is True

            # 3. Search vehicle by partial registration number
            search_resp = await client.get(
                f"/api/v1/vehicles/search?registration_number={plate_num[:6]}",
                headers=headers,
            )
            assert search_resp.status_code == 200
            matches = search_resp.json()
            assert any(v["registration_number"] == plate_num for v in matches)

            # 4. Fetch vehicle details and confirm total_detections == 1 (deduplicated)
            detail_resp = await client.get(
                f"/api/v1/vehicles/{vehicle_id}",
                headers=headers,
            )
            assert detail_resp.status_code == 200
            detail = detail_resp.json()
            assert detail["total_detections"] == 1
            assert len(detail["plates"]) == 1

            # 5. Manually edit / correct OCR misread plate
            corrected_plate = f"RJ59SK{uuid.uuid4().int % 9000 + 1000}"
            patch_resp = await client.patch(
                f"/api/v1/vehicles/{vehicle_id}",
                headers=headers,
                json={"registration_number": corrected_plate, "vehicle_type": "motorcycle"},
            )
            assert patch_resp.status_code == 200
            assert patch_resp.json()["registration_number"] == corrected_plate
            assert patch_resp.json()["plates"][0]["normalized_plate"] == corrected_plate

            # 6. Smart-merge second duplicate misread vehicle into corrected_plate
            dup_plate = f"RJ59S{uuid.uuid4().int % 9000 + 1000}"
            dup_ingest = await client.post(
                "/api/v1/vehicles/detections",
                headers=headers,
                json={
                    "camera_id": str(camera_id),
                    "tracking_id": f"TRK-DUP-{uuid.uuid4().hex[:6]}",
                    "vehicle_type": "motorcycle",
                    "confidence": 0.90,
                    "bounding_box": {"x1": 10, "y1": 10, "x2": 100, "y2": 100},
                    "raw_ocr_text": dup_plate,
                    "normalized_plate": dup_plate,
                    "ocr_confidence": 0.85,
                    "needs_manual_review": False,
                },
            )
            assert dup_ingest.status_code == 201
            dup_veh_id = dup_ingest.json()["vehicle_id"]
            merge_resp = await client.patch(
                f"/api/v1/vehicles/{dup_veh_id}",
                headers=headers,
                json={"registration_number": corrected_plate},
            )
            assert merge_resp.status_code == 200
            merged = merge_resp.json()
            assert merged["id"] == str(vehicle_id)
            assert merged["total_detections"] == 2
            assert len(merged["plates"]) == 2
    finally:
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
