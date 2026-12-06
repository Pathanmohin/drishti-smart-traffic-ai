"""Vehicle and ANPR registration plate models."""

from datetime import datetime
from typing import List, Optional
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Vehicle(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracked vehicle entity indexed by normalized registration number."""

    __tablename__ = "vehicles"

    registration_number: Mapped[Optional[str]] = mapped_column(
        String(32), unique=True, index=True, nullable=True
    )
    vehicle_type: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # car, motorcycle, scooter, bus, truck, auto_rickshaw, other
    make_model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    color: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    first_detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    last_detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    total_detections: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    plates: Mapped[List["VehiclePlate"]] = relationship(back_populates="vehicle")


class VehiclePlate(UUIDPrimaryKeyMixin, Base):
    """Individual ANPR OCR observation associated with a camera and vehicle."""

    __tablename__ = "vehicle_plates"

    vehicle_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    raw_ocr_text: Mapped[str] = mapped_column(String(32), nullable=False)
    normalized_plate: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    ocr_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    needs_manual_review: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    plate_image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    ocr_engine: Mapped[str] = mapped_column(String(64), default="rapidocr", nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    vehicle: Mapped[Optional["Vehicle"]] = relationship(back_populates="plates")
