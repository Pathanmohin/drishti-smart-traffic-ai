"""Camera and detection region (ROI) models."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Camera(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Traffic CCTV/IP camera or authorized video source."""

    __tablename__ = "cameras"

    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    location: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="Jaipur", nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), default="Rajasthan", nullable=False)
    latitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(9, 6), nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(32), default="rtsp", nullable=False
    )  # rtsp, file, onvif
    rtsp_url_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    camera_brand: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    onvif_host: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    onvif_port: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default="inactive", nullable=False, index=True
    )  # active, inactive, offline, error, maintenance
    fps_target: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    resolution_width: Mapped[int] = mapped_column(Integer, default=1280, nullable=False)
    resolution_height: Mapped[int] = mapped_column(Integer, default=720, nullable=False)
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    regions: Mapped[List["CameraRegion"]] = relationship(
        back_populates="camera",
        cascade="all, delete-orphan",
    )


class CameraRegion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Configured detection polygon/line (stop-line, zebra crossing, signal ROI)."""

    __tablename__ = "camera_regions"

    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    region_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # stop_line, zebra_crossing, detection_roi, traffic_signal_roi, lane
    polygon_points: Mapped[List[Dict[str, float]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    rule_config: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    camera: Mapped["Camera"] = relationship(back_populates="regions")
