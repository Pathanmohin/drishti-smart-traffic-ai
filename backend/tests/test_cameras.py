"""Integration tests for Camera CRUD, encrypted RTSP storage, ROI regions, and stream probing."""

from pathlib import Path
import uuid

import cv2
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.database.session import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Camera, OfficerAction, RevokedToken, User


def _write_test_mp4(path: Path) -> Path:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, 10.0, (320, 240))
    assert writer.isOpened()
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    for _ in range(5):
        writer.write(frame)
    writer.release()
    return path


@pytest.mark.asyncio
async def test_camera_crud_regions_encryption_and_probe(tmp_path: Path) -> None:
    """Verify encrypted RTSP storage, masked responses, ROI regions, and stream probe."""
    rtsp_cam_code = f"JPR-RTSP-{uuid.uuid4().hex[:6].upper()}"
    file_cam_code = f"JPR-FILE-{uuid.uuid4().hex[:6].upper()}"
    officer_email = f"cam_officer_{uuid.uuid4().hex[:8]}@smarttraffic.dev"
    created_camera_ids: list[uuid.UUID] = []
    created_officer_id: uuid.UUID | None = None

    sample_video = _write_test_mp4(tmp_path / "ajmeri_gate.mp4")

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Login as seeded admin
            login_resp = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "admin@smarttraffic.dev",
                    "password": "ChangeMe@Jaipur2026",
                },
            )
            assert login_resp.status_code == 200
            admin_headers = {
                "Authorization": f"Bearer {login_resp.json()['access_token']}"
            }

            # 1. Create RTSP camera with credentials and verify zero secret exposure
            rtsp_resp = await client.post(
                "/api/v1/cameras",
                headers=admin_headers,
                json={
                    "code": rtsp_cam_code,
                    "name": "Ajmeri Gate North",
                    "location": "MI Road & Ajmeri Gate Junction, Jaipur",
                    "source_type": "rtsp",
                    "rtsp_url": "rtsp://camadmin:SecretPass99@192.168.1.50:554/h264",
                    "camera_brand": "Hikvision",
                    "fps_target": 5,
                },
            )
            assert rtsp_resp.status_code == 201
            rtsp_cam = rtsp_resp.json()
            created_camera_ids.append(uuid.UUID(rtsp_cam["id"]))
            assert rtsp_cam["has_stream_source"] is True
            assert "SecretPass99" not in str(rtsp_cam)
            assert "camadmin" not in str(rtsp_cam)
            assert (
                rtsp_cam["stream_source_masked"]
                == "rtsp://***:***@192.168.1.50:554/h264"
            )

            # Confirm encrypted at rest in PostgreSQL
            async with AsyncSessionLocal() as db_session:
                db_cam = (
                    await db_session.execute(
                        select(Camera).where(Camera.id == uuid.UUID(rtsp_cam["id"]))
                    )
                ).scalar_one()
                assert db_cam.rtsp_url_encrypted is not None
                assert "SecretPass99" not in db_cam.rtsp_url_encrypted

            # 2. Create local file camera and test live OpenCV probe
            file_resp = await client.post(
                "/api/v1/cameras",
                headers=admin_headers,
                json={
                    "code": file_cam_code,
                    "name": "Statue Circle Sample Feed",
                    "location": "Statue Circle, Jaipur",
                    "source_type": "file",
                    "rtsp_url": str(sample_video),
                },
            )
            assert file_resp.status_code == 201
            file_cam_id = uuid.UUID(file_resp.json()["id"])
            created_camera_ids.append(file_cam_id)

            probe_ok = await client.post(
                f"/api/v1/cameras/{file_cam_id}/test-connection",
                headers=admin_headers,
            )
            assert probe_ok.status_code == 200
            probe_data = probe_ok.json()
            assert probe_data["reachable"] is True
            assert probe_data["status"] == "active"
            assert probe_data["stream_metadata"]["width"] == 320
            assert probe_data["stream_metadata"]["height"] == 240

            # 3. Add and delete stop-line region
            region_resp = await client.post(
                f"/api/v1/cameras/{file_cam_id}/regions",
                headers=admin_headers,
                json={
                    "name": "Northbound Stop Line",
                    "region_type": "stop_line",
                    "polygon_points": [
                        {"x": 0.15, "y": 0.72},
                        {"x": 0.85, "y": 0.72},
                    ],
                    "rule_config": {"direction": "northbound"},
                },
            )
            assert region_resp.status_code == 201
            region_id = region_resp.json()["id"]

            detail_resp = await client.get(
                f"/api/v1/cameras/{file_cam_id}",
                headers=admin_headers,
            )
            assert detail_resp.status_code == 200
            assert len(detail_resp.json()["regions"]) == 1

            del_region = await client.delete(
                f"/api/v1/cameras/{file_cam_id}/regions/{region_id}",
                headers=admin_headers,
            )
            assert del_region.status_code == 200

            # 4. Dashboard camera status summary
            status_resp = await client.get(
                "/api/v1/dashboard/camera-status",
                headers=admin_headers,
            )
            assert status_resp.status_code == 200
            assert status_resp.json()["active_cameras"] >= 1

            # 5. RBAC check: field_officer can read cameras but cannot create or test
            officer_resp = await client.post(
                "/api/v1/users",
                headers=admin_headers,
                json={
                    "email": officer_email,
                    "password": "OfficerPass123",
                    "full_name": "Field Officer Cam Test",
                    "role_names": ["field_officer"],
                },
            )
            assert officer_resp.status_code == 201
            created_officer_id = uuid.UUID(officer_resp.json()["id"])

            officer_login = await client.post(
                "/api/v1/auth/login",
                json={"email": officer_email, "password": "OfficerPass123"},
            )
            officer_headers = {
                "Authorization": f"Bearer {officer_login.json()['access_token']}"
            }

            assert (
                await client.get("/api/v1/cameras", headers=officer_headers)
            ).status_code == 200
            assert (
                await client.post(
                    "/api/v1/cameras",
                    headers=officer_headers,
                    json={
                        "code": "JPR-UNAUTH-1",
                        "name": "Blocked",
                        "location": "Jaipur",
                    },
                )
            ).status_code == 403
            assert (
                await client.post(
                    f"/api/v1/cameras/{file_cam_id}/test-connection",
                    headers=officer_headers,
                )
            ).status_code == 403

            # 6. Soft-deactivate camera
            deact_resp = await client.delete(
                f"/api/v1/cameras/{file_cam_id}",
                headers=admin_headers,
            )
            assert deact_resp.status_code == 200
            assert deact_resp.json()["is_active"] is False
            assert deact_resp.json()["status"] == "inactive"
    finally:
        async with AsyncSessionLocal() as cleanup:
            if created_camera_ids:
                await cleanup.execute(
                    delete(OfficerAction).where(
                        OfficerAction.camera_id.in_(created_camera_ids)
                    )
                )
                await cleanup.execute(
                    delete(AuditLog).where(
                        AuditLog.resource_id.in_([str(cid) for cid in created_camera_ids])
                    )
                )
                await cleanup.execute(
                    delete(Camera).where(Camera.id.in_(created_camera_ids))
                )
            if created_officer_id is not None:
                await cleanup.execute(
                    delete(RevokedToken).where(RevokedToken.user_id == created_officer_id)
                )
                await cleanup.execute(
                    delete(AuditLog).where(AuditLog.actor_email == officer_email)
                )
                await cleanup.execute(
                    delete(User).where(User.id == created_officer_id)
                )
            await cleanup.commit()
