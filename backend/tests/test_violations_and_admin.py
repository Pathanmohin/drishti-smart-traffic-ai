"""Integration tests for Violations, Evidence Integrity, Dashboard, Reports, Audit & Settings."""

import hashlib
import json
import shutil
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Camera,
    Evidence,
    Notification,
    OfficerAction,
    Vehicle,
    VehiclePlate,
    Violation,
    ViolationReview,
)


def _create_temp_evidence_bundle(rel_folder: str) -> tuple[str, str, str]:
    """Create a real SHA-256 verified evidence bundle under EVIDENCE_BASE_PATH."""
    base = get_settings().resolved_evidence_path
    bundle_dir = base / rel_folder
    bundle_dir.mkdir(parents=True, exist_ok=True)

    orig_bytes = b"\xff\xd8\xff\xe0MOCK_JPEG_ORIGINAL_FRAME"
    ann_bytes = b"\xff\xd8\xff\xe0MOCK_JPEG_ANNOTATED_FRAME"
    (bundle_dir / "original.jpg").write_bytes(orig_bytes)
    (bundle_dir / "annotated.jpg").write_bytes(ann_bytes)

    file_hashes = {
        "original.jpg": hashlib.sha256(orig_bytes).hexdigest(),
        "annotated.jpg": hashlib.sha256(ann_bytes).hexdigest(),
    }
    metadata = {"test_bundle": rel_folder}
    canonical = json.dumps(
        {"file_hashes": file_hashes, "metadata": metadata},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    bundle_checksum = hashlib.sha256(canonical).hexdigest()

    (bundle_dir / "manifest.json").write_text(
        json.dumps(
            {
                "bundle_checksum_sha256": bundle_checksum,
                "file_hashes_sha256": file_hashes,
                "metadata": metadata,
            }
        ),
        encoding="utf-8",
    )
    return (
        f"{rel_folder}/original.jpg",
        f"{rel_folder}/annotated.jpg",
        bundle_checksum,
    )


@pytest.mark.asyncio
async def test_violation_workflow_evidence_reports_and_settings() -> None:
    """End-to-end test of violation ingestion, evidence verification, review, and reports."""
    cam_code = f"JPR-VIO-{uuid.uuid4().hex[:6].upper()}"
    plate_num = f"RJ14CD{uuid.uuid4().int % 9000 + 1000}"
    rel_folder = f"test_bundles/{uuid.uuid4().hex[:10]}"
    orig_rel, ann_rel, checksum = _create_temp_evidence_bundle(rel_folder)

    camera_id: uuid.UUID | None = None
    violation_id: uuid.UUID | None = None
    vehicle_id: uuid.UUID | None = None

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "admin@smarttraffic.dev",
                    "password": "ChangeMe@Jaipur2026",
                },
            )
            assert login.status_code == 200
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            cam_resp = await client.post(
                "/api/v1/cameras",
                headers=headers,
                json={
                    "code": cam_code,
                    "name": "Hawa Mahal Square",
                    "location": "Badi Chaupar, Jaipur",
                    "source_type": "file",
                },
            )
            assert cam_resp.status_code == 201
            camera_id = uuid.UUID(cam_resp.json()["id"])

            # 1. Ingest violation + evidence
            vio_resp = await client.post(
                "/api/v1/violations",
                headers=headers,
                json={
                    "camera_id": str(camera_id),
                    "tracking_id": "JPR01-000501",
                    "violation_type": "no_helmet",
                    "confidence": 0.91,
                    "vehicle_type": "motorcycle",
                    "registration_number": plate_num,
                    "raw_ocr_text": plate_num,
                    "ocr_confidence": 0.88,
                    "needs_plate_manual_review": False,
                    "original_image_path": orig_rel,
                    "annotated_image_path": ann_rel,
                    "checksum": checksum,
                    "model_version": "helmet-yolo-v1",
                },
            )
            assert vio_resp.status_code == 201
            vio_data = vio_resp.json()
            violation_id = uuid.UUID(vio_data["id"])
            vehicle_id = uuid.UUID(vio_data["vehicle_id"])
            evidence_id = vio_data["evidence_id"]
            assert vio_data["review_status"] == "pending"
            assert vio_data["vahan_preview"]["is_simulated"] is True

            # 2. List & filter violations + stats
            list_resp = await client.get(
                f"/api/v1/violations?registration_number={plate_num}&violation_type=no_helmet",
                headers=headers,
            )
            assert list_resp.status_code == 200
            assert list_resp.json()["total"] == 1

            stats_resp = await client.get(
                "/api/v1/violations/statistics",
                headers=headers,
            )
            assert stats_resp.status_code == 200
            assert stats_resp.json()["pending"] >= 1

            # 3. Verify evidence media streaming and SHA-256 integrity
            media_resp = await client.get(
                f"/api/v1/evidence/{evidence_id}/media/original",
                headers=headers,
            )
            assert media_resp.status_code == 200
            assert media_resp.headers["content-type"].startswith("image/jpeg")

            verify_resp = await client.get(
                f"/api/v1/evidence/{evidence_id}/verify",
                headers=headers,
            )
            assert verify_resp.status_code == 200
            assert verify_resp.json()["verified"] is True

            # 4. Officer review -> approved -> simulated challan
            review_resp = await client.post(
                f"/api/v1/violations/{violation_id}/review",
                headers=headers,
                json={"action": "approved", "remarks": "Clear no-helmet evidence"},
            )
            assert review_resp.status_code == 200
            reviewed = review_resp.json()
            assert reviewed["review_status"] == "approved"
            assert reviewed["challan_status"] == "simulated_issued"
            assert len(reviewed["reviews"]) == 1

            # 5. Appeal flow
            appeal_resp = await client.post(
                f"/api/v1/violations/{violation_id}/appeal",
                headers=headers,
                json={"remarks": "Citizen submitted helmet medical exemption appeal"},
            )
            assert appeal_resp.status_code == 200
            assert appeal_resp.json()["review_status"] == "appealed"

            # 6. Dashboard summary & trends
            dash_sum = await client.get("/api/v1/dashboard/summary", headers=headers)
            assert dash_sum.status_code == 200
            assert dash_sum.json()["total_violations"] >= 1

            dash_trends = await client.get(
                "/api/v1/dashboard/trends?days=7", headers=headers
            )
            assert dash_trends.status_code == 200
            assert len(dash_trends.json()["daily_series"]) == 7

            # 7. Notifications check & mark read
            notif_resp = await client.get(
                "/api/v1/notifications?unread_only=true", headers=headers
            )
            assert notif_resp.status_code == 200
            assert notif_resp.json()["total"] >= 1
            first_notif_id = notif_resp.json()["items"][0]["id"]
            read_resp = await client.post(
                f"/api/v1/notifications/{first_notif_id}/read", headers=headers
            )
            assert read_resp.status_code == 200
            assert read_resp.json()["is_read"] is True

            # 8. Daily, monthly, CSV & PDF reports
            daily_rep = await client.get("/api/v1/reports/daily", headers=headers)
            assert daily_rep.status_code == 200
            monthly_rep = await client.get("/api/v1/reports/monthly", headers=headers)
            assert monthly_rep.status_code == 200

            csv_rep = await client.get(
                "/api/v1/reports/export?format=csv", headers=headers
            )
            assert csv_rep.status_code == 200
            assert "text/csv" in csv_rep.headers["content-type"]
            assert plate_num in csv_rep.text

            pdf_rep = await client.get(
                "/api/v1/reports/export?format=pdf", headers=headers
            )
            assert pdf_rep.status_code == 200
            assert pdf_rep.headers["content-type"] == "application/pdf"
            assert pdf_rep.content.startswith(b"%PDF-1.4")

            # 9. Audit logs & system settings
            audit_resp = await client.get(
                "/api/v1/audit-logs?action=violation", headers=headers
            )
            assert audit_resp.status_code == 200
            assert audit_resp.json()["total"] >= 1

            settings_resp = await client.get("/api/v1/settings", headers=headers)
            assert settings_resp.status_code == 200
            assert len(settings_resp.json()) >= 4
    finally:
        bundle_path = get_settings().resolved_evidence_path / rel_folder
        if bundle_path.exists():
            shutil.rmtree(bundle_path, ignore_errors=True)
        test_bundles_root = get_settings().resolved_evidence_path / "test_bundles"
        if test_bundles_root.exists() and not any(test_bundles_root.iterdir()):
            test_bundles_root.rmdir()

        async with AsyncSessionLocal() as cleanup:
            if violation_id is not None:
                await cleanup.execute(
                    delete(Notification).where(Notification.violation_id == violation_id)
                )
                await cleanup.execute(
                    delete(OfficerAction).where(OfficerAction.violation_id == violation_id)
                )
                await cleanup.execute(
                    delete(ViolationReview).where(
                        ViolationReview.violation_id == violation_id
                    )
                )
                await cleanup.execute(
                    delete(Evidence).where(Evidence.violation_id == violation_id)
                )
                await cleanup.execute(
                    delete(Violation).where(Violation.id == violation_id)
                )
            if camera_id is not None:
                await cleanup.execute(
                    delete(VehiclePlate).where(VehiclePlate.camera_id == camera_id)
                )
                await cleanup.execute(
                    delete(AuditLog).where(
                        AuditLog.resource_id.in_(
                            [str(camera_id)]
                            + ([str(violation_id)] if violation_id else [])
                        )
                    )
                )
                await cleanup.execute(delete(Camera).where(Camera.id == camera_id))
            if vehicle_id is not None:
                await cleanup.execute(delete(Vehicle).where(Vehicle.id == vehicle_id))
            await cleanup.commit()
