"""Unit and integration tests for JWT auth, RBAC, token revocation, and users API."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.security import create_jwt_token, decode_jwt_token
from app.database.session import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, RevokedToken, User


def test_jwt_token_type_isolation() -> None:
    """Access tokens must not validate as refresh tokens and vice versa."""
    access_tok, _, _ = create_jwt_token(subject="user-123", token_type="access")
    refresh_tok, _, _ = create_jwt_token(subject="user-123", token_type="refresh")

    assert decode_jwt_token(access_tok, expected_type="access")["sub"] == "user-123"
    assert decode_jwt_token(refresh_tok, expected_type="refresh")["sub"] == "user-123"

    with pytest.raises(ValueError):
        decode_jwt_token(access_tok, expected_type="refresh")

    with pytest.raises(ValueError):
        decode_jwt_token(refresh_tok, expected_type="access")


@pytest.mark.asyncio
async def test_auth_lifecycle_and_rbac_enforcement() -> None:
    """Verify login, refresh rotation, logout revocation, user CRUD, and RBAC."""
    test_email = f"officer_{uuid.uuid4().hex[:8]}@smarttraffic.dev"
    test_badge = f"JPR-TST-{uuid.uuid4().hex[:6].upper()}"
    created_user_id: uuid.UUID | None = None

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Invalid login -> 401
            bad_login = await client.post(
                "/api/v1/auth/login",
                json={"email": "admin@smarttraffic.dev", "password": "WrongPassword1"},
            )
            assert bad_login.status_code == 401

            # 2. Seeded admin login -> 200
            admin_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "admin@smarttraffic.dev",
                    "password": "ChangeMe@Jaipur2026",
                },
            )
            assert admin_login.status_code == 200
            admin_tokens = admin_login.json()
            assert admin_tokens["token_type"] == "bearer"
            assert "super_admin" in admin_tokens["user"]["roles"]
            admin_headers = {"Authorization": f"Bearer {admin_tokens['access_token']}"}

            # 3. GET /auth/me -> 200
            me_resp = await client.get("/api/v1/auth/me", headers=admin_headers)
            assert me_resp.status_code == 200
            assert me_resp.json()["email"] == "admin@smarttraffic.dev"

            # 4. GET /roles -> 200
            roles_resp = await client.get("/api/v1/roles", headers=admin_headers)
            assert roles_resp.status_code == 200
            assert len(roles_resp.json()) >= 6

            # 5. Create a field_officer user -> 201
            create_resp = await client.post(
                "/api/v1/users",
                headers=admin_headers,
                json={
                    "email": test_email,
                    "password": "OfficerPass123",
                    "full_name": "Constable Rajesh Sharma",
                    "badge_number": test_badge,
                    "designation": "Traffic Constable",
                    "role_names": ["field_officer"],
                },
            )
            assert create_resp.status_code == 201
            created = create_resp.json()
            created_user_id = uuid.UUID(created["id"])
            assert "hashed_password" not in created
            assert created["roles"] == ["field_officer"]

            # 6. Search paginated users -> 200
            list_resp = await client.get(
                f"/api/v1/users?search={test_badge}",
                headers=admin_headers,
            )
            assert list_resp.status_code == 200
            assert list_resp.json()["total"] == 1

            # 7. Update officer -> 200
            update_resp = await client.put(
                f"/api/v1/users/{created_user_id}",
                headers=admin_headers,
                json={"designation": "Head Constable"},
            )
            assert update_resp.status_code == 200
            assert update_resp.json()["designation"] == "Head Constable"

            # 8. Login as field_officer and verify RBAC blocks /users (403)
            officer_login = await client.post(
                "/api/v1/auth/login",
                json={"email": test_email, "password": "OfficerPass123"},
            )
            assert officer_login.status_code == 200
            officer_tokens = officer_login.json()
            officer_headers = {
                "Authorization": f"Bearer {officer_tokens['access_token']}"
            }

            forbidden_users = await client.get("/api/v1/users", headers=officer_headers)
            assert forbidden_users.status_code == 403

            officer_me = await client.get("/api/v1/auth/me", headers=officer_headers)
            assert officer_me.status_code == 200

            # 9. Refresh token rotation & single-use enforcement
            refresh_resp = await client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": officer_tokens["refresh_token"]},
            )
            assert refresh_resp.status_code == 200
            rotated_tokens = refresh_resp.json()

            reused_refresh = await client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": officer_tokens["refresh_token"]},
            )
            assert reused_refresh.status_code == 401

            # 10. Logout revokes access & refresh tokens
            rotated_headers = {
                "Authorization": f"Bearer {rotated_tokens['access_token']}"
            }
            logout_resp = await client.post(
                "/api/v1/auth/logout",
                headers=rotated_headers,
                json={"refresh_token": rotated_tokens["refresh_token"]},
            )
            assert logout_resp.status_code == 200

            revoked_me = await client.get("/api/v1/auth/me", headers=rotated_headers)
            assert revoked_me.status_code == 401
    finally:
        if created_user_id is not None:
            async with AsyncSessionLocal() as cleanup_session:
                await cleanup_session.execute(
                    delete(RevokedToken).where(RevokedToken.user_id == created_user_id)
                )
                await cleanup_session.execute(
                    delete(AuditLog).where(AuditLog.actor_email == test_email)
                )
                await cleanup_session.execute(
                    delete(User).where(User.id == created_user_id)
                )
                await cleanup_session.commit()
