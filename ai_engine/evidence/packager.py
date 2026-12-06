"""Tamper-evident violation evidence generator, SHA-256 verifier, and SSD retention manager."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
from typing import Dict, List, Optional

import cv2
import numpy as np

from ai_engine.camera.base import FramePacket
from ai_engine.core.geometry import BoundingBox


@dataclass(frozen=True)
class EvidencePackageRequest:
    """Input artifacts and metadata for building a tamper-evident evidence bundle."""

    violation_ref: str
    camera_id: str
    violation_type: str
    detected_at: datetime
    confidence: float
    ai_model_version: str
    tracking_id: Optional[str]
    original_frame: np.ndarray
    vehicle_bbox: Optional[BoundingBox] = None
    plate_crop: Optional[np.ndarray] = None
    buffered_frames: Optional[List[FramePacket]] = None
    review_status: str = "pending"
    plate_text: Optional[str] = None
    extra_metadata: Optional[Dict[str, object]] = None


@dataclass(frozen=True)
class EvidencePackageResult:
    """Saved file paths (relative to base_path) and cryptographic checksum."""

    bundle_dir: str
    original_image_path: str
    annotated_image_path: str
    vehicle_crop_path: Optional[str]
    plate_image_path: Optional[str]
    video_clip_path: Optional[str]
    manifest_path: str
    checksum: str


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file on disk."""
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_bundle_checksum(file_hashes: Dict[str, str], metadata: Dict[str, object]) -> str:
    """Compute deterministic SHA-256 checksum over artifact digests and metadata."""
    canonical = json.dumps(
        {"file_hashes": file_hashes, "metadata": metadata},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class EvidencePackager:
    """Writes tamper-evident images, optional short video clip, and SHA-256 manifest."""

    def __init__(
        self,
        base_path: Path,
        save_video_clips: bool = True,
        clip_fps: float = 5.0,
    ) -> None:
        self.base_path = Path(base_path).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.save_video_clips = save_video_clips
        self.clip_fps = clip_fps

    def _build_annotated_frame(self, req: EvidencePackageRequest) -> np.ndarray:
        annotated = req.original_frame.copy()
        if req.vehicle_bbox is not None:
            x1, y1, x2, y2 = req.vehicle_bbox.as_int_tuple()
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 0, 230), 2)
            tag = (
                f"{req.violation_type.upper()} ({req.confidence:.2f})"
                + (f" [{req.plate_text}]" if req.plate_text else "")
            )
            cv2.putText(
                annotated,
                tag,
                (x1, max(22, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 230),
                2,
                cv2.LINE_AA,
            )

        # Forensic banner strip at top-left
        ts_str = req.detected_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        banner = (
            f"CAM:{req.camera_id} | {ts_str} | TRK:{req.tracking_id or '-'} | "
            f"MODEL:{req.ai_model_version}"
        )
        cv2.rectangle(annotated, (0, 0), (annotated.shape[1], 28), (15, 23, 42), -1)
        cv2.putText(
            annotated,
            banner,
            (8, 19),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        return annotated

    def _write_video_clip(
        self, clip_path: Path, frames: List[FramePacket]
    ) -> Optional[Path]:
        if not frames:
            return None
        first = frames[0].frame
        h, w = first.shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(clip_path), fourcc, max(self.clip_fps, 1.0), (w, h))
        if not writer.isOpened():
            return None
        try:
            for pkt in frames:
                img = pkt.frame
                if img.shape[1] != w or img.shape[0] != h:
                    img = cv2.resize(img, (w, h))
                writer.write(img)
        finally:
            writer.release()
        return clip_path if clip_path.exists() and clip_path.stat().st_size > 0 else None

    def create_package(self, req: EvidencePackageRequest) -> EvidencePackageResult:
        """Persist violation evidence artifacts and compute SHA-256 integrity manifest."""
        date_folder = req.detected_at.astimezone(timezone.utc).strftime("%Y-%m-%d")
        safe_cam = req.camera_id.replace("/", "_")
        safe_ref = req.violation_ref.replace("/", "_")

        rel_dir = Path(date_folder) / safe_cam / safe_ref
        abs_dir = self.base_path / rel_dir
        abs_dir.mkdir(parents=True, exist_ok=True)

        file_hashes: Dict[str, str] = {}

        # 1. Original unmodified frame
        orig_path = abs_dir / "original.jpg"
        cv2.imwrite(str(orig_path), req.original_frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
        file_hashes["original.jpg"] = compute_file_sha256(orig_path)

        # 2. Annotated frame
        annotated_img = self._build_annotated_frame(req)
        ann_path = abs_dir / "annotated.jpg"
        cv2.imwrite(str(ann_path), annotated_img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        file_hashes["annotated.jpg"] = compute_file_sha256(ann_path)

        # 3. Cropped vehicle image
        rel_vehicle_path: Optional[str] = None
        if req.vehicle_bbox is not None:
            veh_crop = req.vehicle_bbox.crop(req.original_frame, padding=8)
            if veh_crop.size > 0:
                veh_path = abs_dir / "vehicle_crop.jpg"
                cv2.imwrite(str(veh_path), veh_crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
                file_hashes["vehicle_crop.jpg"] = compute_file_sha256(veh_path)
                rel_vehicle_path = str(rel_dir / "vehicle_crop.jpg")

        # 4. Cropped number plate
        rel_plate_path: Optional[str] = None
        if req.plate_crop is not None and req.plate_crop.size > 0:
            plate_path = abs_dir / "plate_crop.jpg"
            cv2.imwrite(str(plate_path), req.plate_crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
            file_hashes["plate_crop.jpg"] = compute_file_sha256(plate_path)
            rel_plate_path = str(rel_dir / "plate_crop.jpg")

        # 5. Short pre/post video clip from ring buffer
        rel_clip_path: Optional[str] = None
        if self.save_video_clips and req.buffered_frames:
            clip_file = self._write_video_clip(
                abs_dir / "clip.mp4", req.buffered_frames
            )
            if clip_file is not None:
                file_hashes["clip.mp4"] = compute_file_sha256(clip_file)
                rel_clip_path = str(rel_dir / "clip.mp4")

        metadata: Dict[str, object] = {
            "violation_ref": req.violation_ref,
            "camera_id": req.camera_id,
            "violation_type": req.violation_type,
            "detected_at_utc": req.detected_at.astimezone(timezone.utc).isoformat(),
            "confidence": round(req.confidence, 4),
            "ai_model_version": req.ai_model_version,
            "tracking_id": req.tracking_id,
            "review_status": req.review_status,
            "plate_text": req.plate_text,
            "extra": req.extra_metadata or {},
        }
        bundle_checksum = compute_bundle_checksum(file_hashes, metadata)

        manifest_payload = {
            "schema_version": "1.0",
            "bundle_checksum_sha256": bundle_checksum,
            "file_hashes_sha256": file_hashes,
            "metadata": metadata,
        }
        manifest_file = abs_dir / "manifest.json"
        manifest_file.write_text(
            json.dumps(manifest_payload, indent=2, sort_keys=True),
            encoding="utf-8",
        )

        return EvidencePackageResult(
            bundle_dir=str(rel_dir),
            original_image_path=str(rel_dir / "original.jpg"),
            annotated_image_path=str(rel_dir / "annotated.jpg"),
            vehicle_crop_path=rel_vehicle_path,
            plate_image_path=rel_plate_path,
            video_clip_path=rel_clip_path,
            manifest_path=str(rel_dir / "manifest.json"),
            checksum=bundle_checksum,
        )


def verify_evidence_integrity(manifest_path: Path) -> tuple[bool, str]:
    """Recompute SHA-256 hashes of all files in a bundle and compare to manifest."""
    if not manifest_path.exists():
        return False, "manifest.json not found"

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_bundle = data.get("bundle_checksum_sha256", "")
    file_hashes: Dict[str, str] = data.get("file_hashes_sha256", {})
    metadata: Dict[str, object] = data.get("metadata", {})
    bundle_dir = manifest_path.parent

    for filename, expected_hash in file_hashes.items():
        artifact = bundle_dir / filename
        if not artifact.exists():
            return False, f"Missing artifact: {filename}"
        actual_hash = compute_file_sha256(artifact)
        if actual_hash != expected_hash:
            return False, f"Tampered artifact detected: {filename}"

    recomputed = compute_bundle_checksum(file_hashes, metadata)
    if recomputed != expected_bundle:
        return False, "Manifest metadata checksum mismatch"

    return True, "ok"


def enforce_storage_retention(
    base_path: Path,
    retention_days: int = 30,
    max_storage_gb: float = 20.0,
) -> int:
    """
    Prune expired date folders (and oldest bundles if exceeding SSD budget).
    Returns number of removed evidence directories.
    """
    if not base_path.exists():
        return 0

    removed = 0
    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=retention_days)).date()

    # 1. Remove date directories older than retention_days
    for entry in sorted(base_path.iterdir()):
        if not entry.is_dir():
            continue
        try:
            folder_date = datetime.strptime(entry.name, "%Y-%m-%d").date()
        except ValueError:
            continue
        if folder_date < cutoff_date:
            shutil.rmtree(entry, ignore_errors=True)
            removed += 1

    # 2. Enforce max_storage_gb cap by deleting oldest violation directories
    max_bytes = int(max_storage_gb * (1024**3))
    total_bytes = sum(
        f.stat().st_size for f in base_path.rglob("*") if f.is_file()
    )
    if total_bytes > max_bytes:
        bundle_dirs = sorted(
            [p.parent for p in base_path.rglob("manifest.json")],
            key=lambda p: p.stat().st_mtime,
        )
        for bdir in bundle_dirs:
            if total_bytes <= max_bytes:
                break
            bsize = sum(f.stat().st_size for f in bdir.rglob("*") if f.is_file())
            shutil.rmtree(bdir, ignore_errors=True)
            total_bytes -= bsize
            removed += 1

    return removed
