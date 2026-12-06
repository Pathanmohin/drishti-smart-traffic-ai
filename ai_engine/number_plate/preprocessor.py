"""Plate crop enhancement: upscaling, deskewing, denoising, and contrast normalization."""

import cv2
import numpy as np


def deskew_plate(image: np.ndarray, max_angle_deg: float = 22.0) -> np.ndarray:
    """Correct small tilt angles on cropped number plates using edge orientation."""
    if image is None or image.size == 0:
        return image
    h, w = image.shape[:2]
    if h < 16 or w < 32:
        return image

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    edges = cv2.Canny(gray, 50, 150)
    coords = np.column_stack(np.where(edges > 0))
    if len(coords) < 25:
        return image

    rect = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))
    angle = float(rect[-1])
    if angle < -45.0:
        angle = 90.0 + angle
    elif angle > 45.0:
        angle = angle - 90.0

    if abs(angle) < 1.5 or abs(angle) > max_angle_deg:
        return image

    center = (w / 2.0, h / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def enhance_plate_image(
    plate_bgr: np.ndarray,
    target_min_height: int = 112,
) -> np.ndarray:
    """
    Upscale, deskew, mildly denoise, sharpen, and apply CLAHE contrast normalization
    to keep thin characters (K, D, B, 8) crisp on Indian number plates.
    """
    if plate_bgr is None or plate_bgr.size == 0:
        return plate_bgr

    img = deskew_plate(plate_bgr)
    h, w = img.shape[:2]
    if h > 0 and h < target_min_height:
        scale = target_min_height / float(h)
        img = cv2.resize(
            img,
            (max(1, int(round(w * scale))), target_min_height),
            interpolation=cv2.INTER_CUBIC,
        )

    denoised = cv2.bilateralFilter(img, d=3, sigmaColor=20, sigmaSpace=20)
    lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
    l_enhanced = clahe.apply(l_chan)
    merged = cv2.merge([l_enhanced, a_chan, b_chan])
    bgr = cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
    blurred = cv2.GaussianBlur(bgr, (0, 0), sigmaX=1.0)
    return cv2.addWeighted(bgr, 1.35, blurred, -0.35, 0)
