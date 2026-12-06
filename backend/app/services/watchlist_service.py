"""Persistent watchlist registry backed by SystemSetting JSONB."""

from datetime import datetime, timezone
from typing import List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SystemSetting, User
from app.schemas.watchlist import WatchlistEntryCreate, WatchlistEntryResponse
from app.services.audit_service import AuditService

WATCHLIST_SETTING_KEY = "watchlist.entries"


def normalize_plate_key(plate: str) -> str:
    """Normalize plate string into compact uppercase alphanumeric key."""
    return "".join(ch for ch in plate.strip().upper() if ch.isalnum())


class WatchlistService:
    """Manage hotlisted plates and evaluate live detections against them."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    async def _get_setting(self) -> Optional[SystemSetting]:
        result = await self.session.execute(
            select(SystemSetting).where(SystemSetting.key == WATCHLIST_SETTING_KEY)
        )
        return result.scalar_one_or_none()

    async def _load_raw_items(self) -> list[dict]:
        setting = await self._get_setting()
        if setting is None or not isinstance(setting.value, dict):
            return []
        items = setting.value.get("items", [])
        return list(items) if isinstance(items, list) else []

    async def _save_raw_items(
        self, items: list[dict], actor: Optional[User] = None
    ) -> None:
        setting = await self._get_setting()
        payload = {"items": items}
        if setting is None:
            setting = SystemSetting(
                key=WATCHLIST_SETTING_KEY,
                value=payload,
                category="enforcement",
                description="Real-time stolen, wanted, and blacklisted registration numbers.",
                updated_by=actor.id if actor else None,
            )
            self.session.add(setting)
        else:
            setting.value = payload
            if actor:
                setting.updated_by = actor.id

    async def list_entries(self) -> List[WatchlistEntryResponse]:
        """Return all watchlist entries sorted newest first."""
        items = await self._load_raw_items()
        entries = [WatchlistEntryResponse(**item) for item in items]
        return sorted(entries, key=lambda e: e.created_at, reverse=True)

    async def add_entry(
        self, payload: WatchlistEntryCreate, actor: User
    ) -> WatchlistEntryResponse:
        """Add or update a vehicle plate on the watchlist."""
        plate = normalize_plate_key(payload.registration_number)
        if len(plate) < 4:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Registration number is too short.",
            )

        items = await self._load_raw_items()
        now_iso = datetime.now(timezone.utc).isoformat()
        existing = next(
            (i for i in items if i.get("registration_number") == plate), None
        )
        if existing is not None:
            existing["category"] = payload.category
            existing["reason"] = payload.reason.strip()
            existing["severity"] = payload.severity
            existing["added_by_email"] = actor.email
            entry_dict = existing
        else:
            entry_dict = {
                "id": str(uuid.uuid4()),
                "registration_number": plate,
                "category": payload.category,
                "reason": payload.reason.strip(),
                "severity": payload.severity,
                "added_by_email": actor.email,
                "hit_count": 0,
                "last_hit_at": None,
                "created_at": now_iso,
            }
            items.append(entry_dict)

        await self._save_raw_items(items, actor=actor)
        self.audit.record(
            action="watchlist.upsert",
            resource_type="watchlist",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=entry_dict["id"],
            details={"registration_number": plate, "category": payload.category},
        )
        await self.session.commit()
        return WatchlistEntryResponse(**entry_dict)

    async def remove_entry(self, entry_id: str, actor: User) -> None:
        """Remove a watchlist entry by ID."""
        items = await self._load_raw_items()
        remaining = [i for i in items if i.get("id") != entry_id]
        if len(remaining) == len(items):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Watchlist entry not found.",
            )
        await self._save_raw_items(remaining, actor=actor)
        self.audit.record(
            action="watchlist.delete",
            resource_type="watchlist",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_id=entry_id,
        )
        await self.session.commit()

    async def record_hit_if_matched(
        self, plate: str, now: datetime
    ) -> Optional[WatchlistEntryResponse]:
        """Check whether normalized plate is hotlisted and increment hit counter."""
        key = normalize_plate_key(plate)
        if not key:
            return None
        items = await self._load_raw_items()
        match = next(
            (i for i in items if i.get("registration_number") == key), None
        )
        if match is None:
            return None
        match["hit_count"] = int(match.get("hit_count", 0)) + 1
        match["last_hit_at"] = now.isoformat()
        await self._save_raw_items(items)
        return WatchlistEntryResponse(**match)
