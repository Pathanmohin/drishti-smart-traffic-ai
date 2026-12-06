"""Idempotent database seed script for roles, permissions, settings, and local dev admin."""

import asyncio
import logging
import os

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.security import hash_password
from app.database.session import AsyncSessionLocal
from app.models import (
    ModelVersion,
    Permission,
    Role,
    SystemSetting,
    User,
    UserRole,
)

logger = logging.getLogger(__name__)

PERMISSIONS_CATALOG = [
    ("cameras:read", "cameras", "View cameras and stream health status"),
    ("cameras:write", "cameras", "Create, update, and deactivate cameras and regions"),
    ("cameras:control", "cameras", "Start, stop, and test camera stream connections"),
    ("violations:read", "violations", "View detected traffic violations and details"),
    ("violations:review", "violations", "Approve, reject, or request manual verification"),
    ("vehicles:read", "vehicles", "Search vehicles and ANPR plate records"),
    ("evidence:read", "evidence", "View original, annotated, and cropped evidence media"),
    ("evidence:export", "evidence", "Export evidence packages and integrity checksums"),
    ("reports:read", "reports", "View analytics and operational reports"),
    ("reports:export", "reports", "Export reports to CSV or PDF"),
    ("users:manage", "users", "Create, update, and manage user accounts"),
    ("roles:manage", "roles", "Manage roles and permission assignments"),
    ("audit:read", "audit", "View security and officer action audit logs"),
    ("settings:manage", "settings", "Update system thresholds and retention settings"),
    ("notifications:read", "notifications", "Read and acknowledge user notifications"),
]

ROLE_DEFINITIONS = {
    "super_admin": {
        "display_name": "Super Administrator",
        "description": "Full platform governance across Jaipur Traffic AI.",
        "permissions": [code for code, _, _ in PERMISSIONS_CATALOG],
    },
    "traffic_admin": {
        "display_name": "Traffic Department Admin",
        "description": "Manages cameras, officers, settings, reports, and reviews.",
        "permissions": [
            "cameras:read",
            "cameras:write",
            "cameras:control",
            "violations:read",
            "violations:review",
            "vehicles:read",
            "evidence:read",
            "evidence:export",
            "reports:read",
            "reports:export",
            "users:manage",
            "audit:read",
            "settings:manage",
            "notifications:read",
        ],
    },
    "supervisor": {
        "display_name": "Traffic Supervisor",
        "description": "Reviews escalated violations, monitors cameras, and exports reports.",
        "permissions": [
            "cameras:read",
            "violations:read",
            "violations:review",
            "vehicles:read",
            "evidence:read",
            "evidence:export",
            "reports:read",
            "reports:export",
            "audit:read",
            "notifications:read",
        ],
    },
    "field_officer": {
        "display_name": "Field Traffic Officer",
        "description": "Field officer verifying violations, searching vehicles, and inspecting evidence.",
        "permissions": [
            "cameras:read",
            "violations:read",
            "violations:review",
            "vehicles:read",
            "evidence:read",
            "notifications:read",
        ],
    },
    "control_room_operator": {
        "display_name": "Control Room Operator",
        "description": "Monitors live camera streams, camera health, and incoming alerts.",
        "permissions": [
            "cameras:read",
            "cameras:control",
            "violations:read",
            "vehicles:read",
            "evidence:read",
            "reports:read",
            "notifications:read",
        ],
    },
    "auditor": {
        "display_name": "Compliance Auditor",
        "description": "Read-only access to audit trails, evidence checksums, and reports.",
        "permissions": [
            "cameras:read",
            "violations:read",
            "vehicles:read",
            "evidence:read",
            "reports:read",
            "audit:read",
            "notifications:read",
        ],
    },
}

DEFAULT_SETTINGS = [
    (
        "jurisdiction",
        {"city": "Jaipur", "state": "Rajasthan", "country": "India", "timezone": "Asia/Kolkata"},
        "general",
        "Default deployment jurisdiction and timezone.",
    ),
    (
        "ai_confidence_thresholds",
        {
            "vehicle": 0.45,
            "anpr": 0.65,
            "helmet": 0.60,
            "seatbelt": 0.70,
            "red_light": 0.75,
            "zebra_crossing": 0.70,
        },
        "ai",
        "Minimum AI confidence thresholds; detections below threshold require manual review.",
    ),
    (
        "evidence_retention",
        {"retention_days": 30, "max_storage_gb": 20, "save_video_clips": True},
        "storage",
        "Local evidence retention and storage limits for MacBook Air M2.",
    ),
    (
        "challan_policy",
        {"simulate_in_dev": True, "require_officer_approval": True},
        "compliance",
        "Prevents real challan issuance in local dev and enforces human-in-the-loop review.",
    ),
]


async def seed_database() -> None:
    """Seed RBAC roles, permissions, initial settings, and local dev admin user."""
    settings = get_settings()
    setup_logging(debug=settings.APP_DEBUG)

    async with AsyncSessionLocal() as session:
        # 1. Seed permissions
        existing_perms = {
            perm.code: perm
            for perm in (await session.execute(select(Permission))).scalars().all()
        }
        for code, module, description in PERMISSIONS_CATALOG:
            if code not in existing_perms:
                perm = Permission(code=code, module=module, description=description)
                session.add(perm)
                existing_perms[code] = perm
        await session.flush()

        # 2. Seed roles and role_permissions
        existing_roles = {
            role.name: role
            for role in (
                await session.execute(
                    select(Role).options(selectinload(Role.permissions))
                )
            )
            .scalars()
            .all()
        }
        for role_name, role_cfg in ROLE_DEFINITIONS.items():
            target_perms = [existing_perms[code] for code in role_cfg["permissions"]]
            if role_name not in existing_roles:
                role = Role(
                    name=role_name,
                    display_name=role_cfg["display_name"],
                    description=role_cfg["description"],
                    is_system=True,
                    permissions=target_perms,
                )
                session.add(role)
                existing_roles[role_name] = role
            else:
                role = existing_roles[role_name]
                existing_codes = {p.code for p in role.permissions}
                for perm in target_perms:
                    if perm.code not in existing_codes:
                        role.permissions.append(perm)
        await session.flush()

        # 3. Seed local development super admin user
        admin_email = os.getenv("SEED_ADMIN_EMAIL", "admin@smarttraffic.dev")
        admin_password = os.getenv("SEED_ADMIN_PASSWORD", "")
        if not admin_password:
            if settings.APP_ENV == "development":
                admin_password = "ChangeMe@Jaipur2026"
            else:
                raise RuntimeError(
                    "SEED_ADMIN_PASSWORD must be set when APP_ENV is not development."
                )

        existing_admin = (
            await session.execute(select(User).where(User.email == admin_email))
        ).scalar_one_or_none()

        if existing_admin is None:
            admin_user = User(
                email=admin_email,
                badge_number="JPR-ADM-001",
                full_name="Jaipur Traffic System Admin",
                designation="System Administrator",
                department_unit="Jaipur Traffic Control Room",
                hashed_password=hash_password(admin_password),
                is_active=True,
                is_superuser=True,
            )
            session.add(admin_user)
            await session.flush()

            session.add(
                UserRole(
                    user_id=admin_user.id,
                    role_id=existing_roles["super_admin"].id,
                    assigned_by=admin_user.id,
                )
            )
            logger.info("Seeded initial development admin user: %s", admin_email)

        # 4. Seed default system settings
        existing_setting_keys = set(
            (await session.execute(select(SystemSetting.key))).scalars().all()
        )
        for key, value, category, description in DEFAULT_SETTINGS:
            if key not in existing_setting_keys:
                session.add(
                    SystemSetting(
                        key=key,
                        value=value,
                        category=category,
                        description=description,
                        is_sensitive=False,
                    )
                )

        # 5. Seed baseline AI model version registry entries
        existing_models = {
            (m.module_name, m.version_tag)
            for m in (await session.execute(select(ModelVersion))).scalars().all()
        }
        baseline_models = [
            (
                "vehicle_detection",
                "0.1.0-dev",
                "yolov8n",
                "AGPL-3.0-prototype",
                "Local M2 prototype; swap to Apache-2.0/MIT or commercial license before production sale.",
            ),
            (
                "anpr",
                "0.1.0-dev",
                "ppocrv4-onnx",
                "Apache-2.0",
                "ONNX Runtime PP-OCRv4 adapter for Apple Silicon compatibility.",
            ),
        ]
        for module_name, version_tag, family, license_type, notes in baseline_models:
            if (module_name, version_tag) not in existing_models:
                session.add(
                    ModelVersion(
                        module_name=module_name,
                        version_tag=version_tag,
                        model_family=family,
                        license_type=license_type,
                        is_active=True,
                        notes=notes,
                    )
                )

        await session.commit()
        logger.info("Database seeding completed successfully.")


if __name__ == "__main__":
    asyncio.run(seed_database())
