"""Number plate color and vehicle category classifier (Private, Commercial, EV, Temp)."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class PlateColorClassification:
    """Detected plate background color and implied Indian plate category."""

    color_scheme: str  # white_black, yellow_black, green_ev, red_temp, blue_diplomatic, unknown
    vehicle_category: str  # private, commercial, electric, temporary, diplomatic, unknown
    confidence: float


def classify_plate_color(plate_bgr: np.ndarray) -> PlateColorClassification:
    """Classify plate background color in HSV space."""
    if plate_bgr is None or plate_bgr.size == 0 or plate_bgr.shape[0] < 8 or plate_bgr.shape[1] < 16:
        return PlateColorClassification("unknown", "unknown", 0.0)

    hsv = cv2.cvtColor(plate_bgr, cv2.COLOR_BGR2HSV)
    total = float(plate_bgr.shape[0] * plate_bgr.shape[1])

    yellow_mask = cv2.inRange(hsv, np.array([15, 90, 100]), np.array([35, 255, 255]))
    green_mask = cv2.inRange(hsv, np.array([36, 70, 70]), np.array([88, 255, 255]))
    blue_mask = cv2.inRange(hsv, np.array([95, 90, 70]), np.array([130, 255, 255]))
    red1 = cv2.inRange(hsv, np.array([0, 100, 90]), np.array([10, 255, 255]))
    red2 = cv2.inRange(hsv, np.array([168, 100, 90]), np.array([180, 255, 255]))
    red_mask = cv2.bitwise_or(red1, red2)

    white_mask = cv2.inRange(hsv, np.array([0, 0, 155]), np.array([180, 55, 255]))
    dark_mask = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([180, 255, 70]))

    ratios = {
        "yellow": float(cv2.countNonZero(yellow_mask)) / total,
        "green": float(cv2.countNonZero(green_mask)) / total,
        "blue": float(cv2.countNonZero(blue_mask)) / total,
        "red": float(cv2.countNonZero(red_mask)) / total,
        "white": float(cv2.countNonZero(white_mask)) / total,
        "dark": float(cv2.countNonZero(dark_mask)) / total,
    }

    if ratios["green"] >= 0.25:
        return PlateColorClassification("green_ev", "electric", round(min(0.95, ratios["green"] + 0.3), 2))
    if ratios["yellow"] >= 0.25:
        return PlateColorClassification("yellow_black", "commercial", round(min(0.95, ratios["yellow"] + 0.3), 2))
    if ratios["red"] >= 0.25:
        return PlateColorClassification("red_temp", "temporary", round(min(0.95, ratios["red"] + 0.3), 2))
    if ratios["blue"] >= 0.25:
        return PlateColorClassification("blue_diplomatic", "diplomatic", round(min(0.95, ratios["blue"] + 0.3), 2))
    if ratios["white"] >= 0.30 and ratios["dark"] >= 0.08:
        return PlateColorClassification("white_black", "private", round(min(0.95, ratios["white"] + 0.2), 2))

    return PlateColorClassification("unknown", "unknown", 0.0)
