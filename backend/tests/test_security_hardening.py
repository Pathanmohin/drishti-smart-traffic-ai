"""Security hardening tests: auth guards, path traversal prevention, and credential redaction."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.database.session import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Camera


@pytest.mark.asyncio
async def test_protected_endpoints_reject_unauthenticated_requests() -> None:
    """All sensitive operational and admin endpoints must require a valid JWT."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for path in [
            "/api/v1/auth/me",
            "/api/v1/users",
            "/api/v1/cameras",
            "/api/v1/violations",
            "/api/v1/vehicles",
            "/api/v1/dashboard/summary",
            "/api/v1/audit-logs",
            "/api/v1/settings",
        ]:
            resp = await client.get(path)
            assert resp.status_code == 401, f"Expected 401 on {path}, got {resp.status_code}"


@pytest.mark.asyncio
async def test_rtsp_secret_never_leaks_in_audit_or_dashboard() -> None:
    """Camera RTSP passwords must never appear in camera lists, dashboard, or audit logs."""
    secret_pw = "UltraSecretCamPw99"
    cam_code = f"JPR-SEC-{uuid.uuid4().hex[:6].upper()}"
    camera_id: uuid.UUID | None = None

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": "admin@smarttraffic.dev", "password": "ChangeMe@Jaipur2026"},
            )
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            cam_resp = await client.post(
                "/api/v1/cameras",
                headers=headers,
                json={
                    "code": cam_code,
                    "name": "Security Test Cam",
                    "location": "Jaipur",
                    "source_type": "rtsp",
                    "rtsp_url": f"rtsp://admin:{secret_pw}@10.0.0.15:554/stream",
                },
            )
            assert cam_resp.status_code == 201
            camera_id = uuid.UUID(cam_resp.json()["id"])

            for endpoint in [
                "/api/v1/cameras",
                "/api/v1/dashboard/camera-status",
                "/api/v1/audit-logs",
            ]:
                resp = await client.get(endpoint, headers=headers)
                assert resp.status_code == 200
                assert secret_pw not in resp.text
    finally:
        if camera_id is not None:
            async with AsyncSessionLocal() as cleanup:
                await cleanup.execute(
                    delete(AuditLog).where(AuditLog.resource_id == str(camera_id))
                )
                await cleanup.execute(delete(Camera).where(Camera.id == camera_id))
                await cleanup.commit()
