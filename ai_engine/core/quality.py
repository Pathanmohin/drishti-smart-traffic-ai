"""Shared image quality checks to prevent false violations from blurry or unclear crops."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class ImageQualityReport:
    """Result of evaluating whether an image crop is clear enough for AI compliance checks."""

    is_usable: bool
    width: int
    height: int
    blur_score: float
    mean_brightness: float
    reason: str


def evaluate_crop_quality(
    crop_bgr: np.ndarray,
    *,
    min_width: int = 36,
    min_height: int = 36,
    min_blur_score: float = 35.0,
    min_brightness: float = 25.0,
    max_brightness: float = 240.0,
) -> ImageQualityReport:
    """Assess crop resolution, sharpness (Laplacian variance), and lighting."""
    if crop_bgr is None or crop_bgr.size == 0:
        return ImageQualityReport(
            is_usable=False,
            width=0,
            height=0,
            blur_score=0.0,
            mean_brightness=0.0,
            reason="empty_crop",
        )

    height, width = crop_bgr.shape[:2]
    if width < min_width or height < min_height:
        return ImageQualityReport(
            is_usable=False,
            width=width,
            height=height,
            blur_score=0.0,
            mean_brightness=0.0,
            reason="resolution_too_low",
        )

    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY) if crop_bgr.ndim == 3 else crop_bgr
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_brightness = float(gray.mean())

    if blur_score < min_blur_score:
        return ImageQualityReport(
            is_usable=False,
            width=width,
            height=height,
            blur_score=round(blur_score, 2),
            mean_brightness=round(mean_brightness, 2),
            reason="too_blurry",
        )

    if mean_brightness < min_brightness or mean_brightness > max_brightness:
        return ImageQualityReport(
            is_usable=False,
            width=width,
            height=height,
            blur_score=round(blur_score, 2),
            mean_brightness=round(mean_brightness, 2),
            reason="poor_lighting_or_glare",
        )

    return ImageQualityReport(
        is_usable=True,
        width=width,
        height=height,
        blur_score=round(blur_score, 2),
        mean_brightness=round(mean_brightness, 2),
        reason="ok",
    )
