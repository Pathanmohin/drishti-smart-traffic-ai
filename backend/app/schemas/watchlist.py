"""Schemas for vehicle hotlist / watchlist alert management."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

WatchlistCategory = Literal["stolen", "wanted", "blacklist", "repeat_offender", "suspicious"]
WatchlistSeverity = Literal["critical", "high", "warning"]


class WatchlistEntryCreate(BaseModel):
    """Request payload to add a vehicle plate to the real-time watchlist."""

    registration_number: str = Field(min_length=4, max_length=32)
    category: WatchlistCategory = "stolen"
    reason: str = Field(min_length=3, max_length=250)
    severity: WatchlistSeverity = "critical"


class WatchlistEntryResponse(BaseModel):
    """Watchlist entry returned by watchlist endpoints."""

    id: str
    registration_number: str
    category: str
    reason: str
    severity: str
    added_by_email: Optional[str] = None
    hit_count: int = 0
    last_hit_at: Optional[datetime] = None
    created_at: datetime
