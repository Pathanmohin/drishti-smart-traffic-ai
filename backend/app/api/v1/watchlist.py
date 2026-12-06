"""Watchlist / Hotlist vehicle plate management endpoints."""

from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_permissions
from app.database.session import get_db
from app.models import User
from app.schemas.watchlist import WatchlistEntryCreate, WatchlistEntryResponse
from app.services.watchlist_service import WatchlistService

router = APIRouter(prefix="/watchlist", tags=["Watchlist & Alerts"])


@router.get(
    "",
    response_model=List[WatchlistEntryResponse],
    summary="List hotlisted / stolen / wanted registration plates",
)
async def list_watchlist(
    _: User = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
) -> List[WatchlistEntryResponse]:
    """Return active watchlist entries."""
    return await WatchlistService(db).list_entries()


@router.post(
    "",
    response_model=WatchlistEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add or update a vehicle plate on the real-time watchlist",
)
async def add_watchlist_entry(
    payload: WatchlistEntryCreate,
    actor: User = Depends(require_permissions("violations:review")),
    db: AsyncSession = Depends(get_db),
) -> WatchlistEntryResponse:
    """Register a stolen/wanted/blacklisted plate for instant scan alerts."""
    return await WatchlistService(db).add_entry(payload, actor=actor)


@router.delete(
    "/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a vehicle plate from the watchlist",
)
async def remove_watchlist_entry(
    entry_id: str,
    actor: User = Depends(require_permissions("violations:review")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a watchlist entry."""
    await WatchlistService(db).remove_entry(entry_id, actor=actor)
