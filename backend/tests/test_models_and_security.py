"""Tests for ORM schema completeness and security cryptographic helpers."""

from app.core.security import (
    decrypt_sensitive_value,
    encrypt_sensitive_value,
    hash_password,
    verify_password,
)
from app.models import Base

EXPECTED_CORE_TABLES = {
    "users",
    "roles",
    "permissions",
    "user_roles",
    "role_permissions",
    "cameras",
    "camera_regions",
    "vehicles",
    "vehicle_plates",
    "detections",
    "violations",
    "evidence",
    "violation_reviews",
    "officer_actions",
    "notifications",
    "audit_logs",
    "model_versions",
    "system_settings",
}


def test_all_required_tables_registered() -> None:
    """All 17 core tables plus role_permissions join table must exist in metadata."""
    registered = set(Base.metadata.tables.keys())
    missing = EXPECTED_CORE_TABLES - registered
    assert not missing, f"Missing SQLAlchemy tables: {missing}"


def test_password_hashing_and_verification() -> None:
    """Argon2 password hashing should verify valid passwords and reject invalid ones."""
    raw = "JaipurOfficer#2026"
    hashed = hash_password(raw)

    assert hashed != raw
    assert verify_password(raw, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_rtsp_credential_encryption_roundtrip() -> None:
    """Sensitive RTSP URLs must be encrypted at rest and roundtrip cleanly."""
    rtsp_url = "rtsp://cam_user:cam_secret@192.168.1.55:554/stream1"
    encrypted = encrypt_sensitive_value(rtsp_url)

    assert encrypted != rtsp_url
    assert "cam_secret" not in encrypted
    assert decrypt_sensitive_value(encrypted) == rtsp_url
