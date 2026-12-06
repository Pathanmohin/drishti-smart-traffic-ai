"""AI model versions, raw detections, violations, evidence, reviews, and officer actions."""

from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class ModelVersion(UUIDPrimaryKeyMixin, Base):
    """Registered AI model version metadata for provenance and licensing audit."""

    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint(
            "module_name", "version_tag", name="uq_model_versions_module_tag"
        ),
    )

    module_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    model_family: Mapped[str] = mapped_column(String(64), nullable=False)
    license_type: Mapped[str] = mapped_column(String(64), nullable=False)
    weights_checksum: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    deployed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class Detection(UUIDPrimaryKeyMixin, Base):
    """Frame-level tracked AI detection record."""

    __tablename__ = "detections"

    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vehicle_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    tracking_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    detection_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    bounding_box: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    model_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Violation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Detected traffic violation pending or completed through officer review."""

    __tablename__ = "violations"

    reference_code: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vehicle_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    plate_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vehicle_plates.id", ondelete="SET NULL"),
        nullable=True,
    )
    tracking_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    violation_type: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # no_helmet, no_seatbelt, red_light, zebra_crossing, triple_riding, other
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    signal_state: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    evidence_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "evidence.id",
            name="fk_violations_evidence_id",
            ondelete="SET NULL",
            use_alter=True,
        ),
        nullable=True,
    )
    review_status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )  # pending, approved, rejected, manual_verification_required, appealed
    challan_status: Mapped[str] = mapped_column(
        String(32), default="not_issued", nullable=False, index=True
    )  # not_issued, simulated_issued, pending_submission, issued, cancelled
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )

    evidence: Mapped[Optional["Evidence"]] = relationship(
        back_populates="violation",
        foreign_keys="Evidence.violation_id",
        uselist=False,
    )
    reviews: Mapped[List["ViolationReview"]] = relationship(
        back_populates="violation",
        cascade="all, delete-orphan",
    )


class Evidence(UUIDPrimaryKeyMixin, Base):
    """Tamper-evident media bundle linked to a violation."""

    __tablename__ = "evidence"

    violation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("violations.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    original_image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    annotated_image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    vehicle_crop_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    plate_image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    video_clip_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    retention_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    violation: Mapped["Violation"] = relationship(
        back_populates="evidence",
        foreign_keys=[violation_id],
    )


class ViolationReview(UUIDPrimaryKeyMixin, Base):
    """Authorized officer review decision and remarks for a violation."""

    __tablename__ = "violation_reviews"

    violation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("violations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    action: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # approved, rejected, manual_verification_required
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )

    violation: Mapped["Violation"] = relationship(back_populates="reviews")


class OfficerAction(UUIDPrimaryKeyMixin, Base):
    """Operational actions performed by officers (e.g. simulated challan, evidence export)."""

    __tablename__ = "officer_actions"

    officer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    violation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("violations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    camera_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    details: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    performed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
