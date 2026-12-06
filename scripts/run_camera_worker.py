"""
Local AI Camera Worker bridging ai_engine -> FastAPI backend.

Usage (with ai_engine/.venv activated):
  python scripts/run_camera_worker.py \
    --camera-id <CAMERA_UUID> \
    --source /path/to/sample.mp4 \
    --source-type file \
    --api-url http://127.0.0.1:8000/api/v1 \
    --email admin@smarttraffic.dev \
    --password ChangeMe@Jaipur2026
"""

import argparse
import logging
import os
from pathlib import Path
import sys
import time

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_engine.camera.base import CameraConfig, CameraSourceType
from ai_engine.camera.opencv_connector import OpenCVCameraConnector
from ai_engine.evidence.packager import EvidencePackager
from ai_engine.number_plate.anpr_pipeline import ANPRPipeline
from ai_engine.pipeline import SmartTrafficPipeline
from ai_engine.tracking.bytetrack_tracker import ByteTrackVehicleTracker
from ai_engine.vehicle_detection.yolo_detector import YOLOVehicleDetector

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("camera_worker")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Smart Traffic AI camera pipeline against local test video or authorized RTSP."
    )
    parser.add_argument("--camera-id", required=True, help="Registered camera UUID from backend")
    parser.add_argument("--source", required=True, help="Local video path or authorized RTSP URL")
    parser.add_argument("--source-type", choices=["file", "rtsp"], default="file")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000/api/v1")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--weights", default="yolov8n.pt")
    parser.add_argument("--fps", type=float, default=5.0)
    parser.add_argument("--max-frames", type=int, default=0, help="0 = run until stream ends")
    parser.add_argument("--evidence-dir", default=str(PROJECT_ROOT / "storage" / "evidence"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    client = httpx.Client(base_url=args.api_url, timeout=15.0)

    login_resp = client.post(
        "/auth/login",
        json={"email": args.email, "password": args.password},
    )
    login_resp.raise_for_status()
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    logger.info("Authenticated camera worker with backend.")

    src_type = CameraSourceType.FILE if args.source_type == "file" else CameraSourceType.RTSP
    cam_cfg = CameraConfig(
        camera_id=args.camera_id,
        name=f"worker-{args.camera_id[:8]}",
        source=args.source,
        source_type=src_type,
        fps_target=args.fps,
        resize_width=1280,
    )
    connector = OpenCVCameraConnector(cam_cfg)
    if not connector.connect():
        raise RuntimeError(f"Unable to open source: {cam_cfg.safe_source}")

    pipeline = SmartTrafficPipeline(
        camera_id=args.camera_id,
        vehicle_detector=YOLOVehicleDetector(
            weights_path=args.weights,
            confidence_threshold=float(os.getenv("VEHICLE_CONFIDENCE_THRESHOLD", "0.45")),
            inference_width=int(os.getenv("AI_INFERENCE_WIDTH", "640")),
            device_preference=os.getenv("AI_DEVICE", "auto"),
        ),
        tracker=ByteTrackVehicleTracker(camera_prefix=args.camera_id[:6].upper()),
        evidence_packager=EvidencePackager(base_path=Path(args.evidence_dir)),
        anpr_pipeline=ANPRPipeline(),
    )

    processed = 0
    try:
        while args.max_frames == 0 or processed < args.max_frames:
            packet = connector.read_frame()
            if packet is None:
                health = connector.get_health()
                if health.state.value == "error":
                    logger.info("Stream ended or errored (%s).", health.last_error)
                    break
                time.sleep(0.02)
                continue

            processed += 1
            output = pipeline.process_frame(packet, connector.get_buffered_frames())

            for trk in output.tracks:
                if trk.is_new:
                    client.post(
                        "/vehicles/detections",
                        headers=headers,
                        json={
                            "camera_id": args.camera_id,
                            "tracking_id": trk.tracking_id,
                            "vehicle_type": trk.vehicle_class.value,
                            "confidence": trk.confidence,
                            "bounding_box": trk.bbox.as_dict(),
                            "detected_at": packet.timestamp_utc.isoformat(),
                            "raw_ocr_text": trk.plate_text,
                            "normalized_plate": trk.plate_text,
                            "ocr_confidence": trk.plate_confidence,
                            "needs_plate_manual_review": trk.plate_confidence < 0.65,
                        },
                    )

            for vio in output.violations:
                client.post(
                    "/violations",
                    headers=headers,
                    json={
                        "camera_id": args.camera_id,
                        "tracking_id": vio.tracking_id,
                        "violation_type": vio.violation_type,
                        "detected_at": vio.detected_at.isoformat(),
                        "confidence": vio.confidence,
                        "signal_state": vio.signal_state,
                        "review_status": vio.review_status,
                        "registration_number": vio.plate_text,
                        "original_image_path": vio.evidence.original_image_path,
                        "annotated_image_path": vio.evidence.annotated_image_path,
                        "vehicle_crop_path": vio.evidence.vehicle_crop_path,
                        "plate_image_path": vio.evidence.plate_image_path,
                        "video_clip_path": vio.evidence.video_clip_path,
                        "checksum": vio.evidence.checksum,
                        "model_version": pipeline.vehicle_detector.model_version,
                        "metadata_json": vio.metadata,
                    },
                )
                logger.info(
                    "Submitted violation %s (track=%s, checksum=%s...)",
                    vio.violation_type,
                    vio.tracking_id,
                    vio.evidence.checksum[:12],
                )
    finally:
        connector.disconnect()
        client.close()
        logger.info("Worker stopped after processing %d sampled frames.", processed)


if __name__ == "__main__":
    main()
