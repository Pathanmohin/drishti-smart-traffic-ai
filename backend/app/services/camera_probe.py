"""Non-blocking stream connectivity probe for RTSP URLs and local video files."""

import asyncio
from dataclasses import dataclass
import os
from typing import Any, Dict, Optional
from urllib.parse import urlparse, urlunparse


@dataclass(frozen=True)
class StreamProbeResult:
    """Outcome of probing a camera stream."""

    reachable: bool
    message: str
    metadata: Optional[Dict[str, Any]] = None


def mask_stream_url(source: str) -> str:
    """Mask username and password in RTSP/HTTP URLs before returning or logging."""
    if not source:
        return ""
    parsed = urlparse(source)
    if parsed.scheme and parsed.netloc and ("@" in parsed.netloc):
        _, host_part = parsed.netloc.rsplit("@", 1)
        return urlunparse(parsed._replace(netloc=f"***:***@{host_part}"))
    return source


def _probe_sync(source: str, source_type: str, timeout_seconds: float) -> StreamProbeResult:
    """Run synchronous OpenCV probe inside a worker thread."""
    safe_src = mask_stream_url(source)
    if not source:
        return StreamProbeResult(
            reachable=False,
            message="No stream URL or file path configured for this camera.",
        )

    if source_type == "file" and not os.path.exists(source):
        return StreamProbeResult(
            reachable=False,
            message=f"Video file not found: {safe_src}",
        )

    try:
        import cv2
    except ImportError:
        return StreamProbeResult(
            reachable=False,
            message="OpenCV is not installed in the backend environment.",
        )

    if source_type == "rtsp":
        timeout_us = int(timeout_seconds * 1_000_000)
        os.environ.setdefault(
            "OPENCV_FFMPEG_CAPTURE_OPTIONS",
            f"rtsp_transport;tcp|stimeout;{timeout_us}",
        )

    capture = cv2.VideoCapture(source)
    try:
        if not capture.isOpened():
            return StreamProbeResult(
                reachable=False,
                message=f"Unable to open stream source: {safe_src}",
            )
        ok, frame = capture.read()
        if not ok or frame is None:
            return StreamProbeResult(
                reachable=False,
                message=f"Stream opened but no video frame could be decoded: {safe_src}",
            )
        height, width = frame.shape[:2]
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        return StreamProbeResult(
            reachable=True,
            message="Stream connection verified successfully.",
            metadata={
                "width": width,
                "height": height,
                "source_fps": round(fps, 2),
            },
        )
    finally:
        capture.release()


async def probe_camera_stream(
    source: str,
    source_type: str,
    timeout_seconds: float = 5.0,
) -> StreamProbeResult:
    """Probe a stream without blocking the FastAPI event loop."""
    return await asyncio.to_thread(_probe_sync, source, source_type, timeout_seconds)
