"""Unit and integration tests for AI Engine camera abstraction and frame capture."""

from pathlib import Path
import time

import cv2
import numpy as np

from ai_engine.camera.base import (
    CameraConfig,
    CameraConnectionState,
    CameraSourceType,
    mask_stream_credentials,
)
from ai_engine.camera.opencv_connector import (
    OpenCVCameraConnector,
    probe_camera_source,
)
from ai_engine.camera.stream_manager import CameraStreamManager


def _create_synthetic_video(path: Path, frame_count: int = 12, width: int = 640, height: int = 360) -> Path:
    """Create a tiny local MP4 video file for deterministic OpenCV testing."""
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, 15.0, (width, height))
    assert writer.isOpened()
    for idx in range(frame_count):
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[:, :] = (20, 40, 60)
        cv2.putText(
            frame,
            f"JPR-TEST-{idx}",
            (40, 180),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            (255, 255, 255),
            2,
        )
        writer.write(frame)
    writer.release()
    return path


def test_mask_stream_credentials_redacts_secrets() -> None:
    """RTSP credentials must be masked in logs and health snapshots."""
    url = "rtsp://admin:SuperSecret@192.168.10.25:554/Streaming/Channels/101"
    masked = mask_stream_credentials(url)
    assert "SuperSecret" not in masked
    assert "admin" not in masked
    assert masked == "rtsp://***:***@192.168.10.25:554/Streaming/Channels/101"


def test_opencv_connector_reads_and_buffers_frames(tmp_path: Path) -> None:
    """OpenCVCameraConnector should connect, resize, buffer, and disconnect cleanly."""
    video_path = _create_synthetic_video(tmp_path / "jaipur_sample.mp4", frame_count=10)
    cfg = CameraConfig(
        camera_id="jpr-cam-001",
        name="Ajmeri Gate Test",
        source=str(video_path),
        source_type=CameraSourceType.FILE,
        fps_target=0.0,  # disable throttle for fast unit test
        resize_width=320,
        ring_buffer_seconds=2,
    )
    connector = OpenCVCameraConnector(cfg)
    assert connector.connect() is True

    frames = []
    for _ in range(5):
        pkt = connector.read_frame()
        if pkt is not None:
            frames.append(pkt)

    assert len(frames) == 5
    assert frames[0].width == 320
    assert frames[0].height == 180
    assert len(connector.get_buffered_frames()) >= 4

    health = connector.get_health()
    assert health.state == CameraConnectionState.CONNECTED
    assert health.frames_read == 5

    connector.disconnect()
    assert connector.get_health().state == CameraConnectionState.DISCONNECTED


def test_probe_camera_source_reports_error_on_missing_file(tmp_path: Path) -> None:
    """Probing a nonexistent source should return False with clear error message."""
    ok, error, meta = probe_camera_source(
        str(tmp_path / "does_not_exist.mp4"),
        source_type=CameraSourceType.FILE,
    )
    assert ok is False
    assert error is not None
    assert meta is None


def test_stream_manager_runs_background_worker(tmp_path: Path) -> None:
    """CameraStreamManager should ingest frames in background and stop cleanly."""
    video_path = _create_synthetic_video(tmp_path / "stream_loop.mp4", frame_count=15)
    manager = CameraStreamManager()
    collected = []

    cfg = CameraConfig(
        camera_id="jpr-cam-mgr",
        name="MI Road Worker Test",
        source=str(video_path),
        source_type=CameraSourceType.FILE,
        fps_target=20.0,
        resize_width=320,
        loop_file=True,
    )

    try:
        manager.start_camera(cfg, on_frame=lambda pkt: collected.append(pkt.frame_index))
        deadline = time.monotonic() + 3.0
        while len(collected) < 3 and time.monotonic() < deadline:
            time.sleep(0.05)

        assert len(collected) >= 3
        health = manager.get_health("jpr-cam-mgr")
        assert health is not None
        assert health.state == CameraConnectionState.CONNECTED
        assert manager.get_latest_frame("jpr-cam-mgr") is not None
    finally:
        manager.stop_all()
