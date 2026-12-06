"""Calibrated 2D geometry helpers for stop-line crossing and zebra-crossing polygons."""

from typing import Dict, List, Sequence, Tuple

import cv2
import numpy as np

Point2D = Tuple[float, float]


def denormalize_points(
    points: Sequence[Dict[str, float]],
    frame_width: int,
    frame_height: int,
) -> List[Point2D]:
    """Convert normalized [0..1] region points into pixel coordinates."""
    return [
        (float(pt["x"]) * frame_width, float(pt["y"]) * frame_height)
        for pt in points
    ]


def _cross2d(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def signed_side_of_line(point: Point2D, line_start: Point2D, line_end: Point2D) -> float:
    """
    Compute signed cross product relative to directed line (line_start -> line_end).
    Positive = left side of vector, Negative = right side, 0 = collinear.
    """
    return _cross2d(
        line_end[0] - line_start[0],
        line_end[1] - line_start[1],
        point[0] - line_start[0],
        point[1] - line_start[1],
    )


def segments_intersect(
    a1: Point2D, a2: Point2D, b1: Point2D, b2: Point2D
) -> bool:
    """Return True if segment (a1, a2) intersects segment (b1, b2)."""
    def _bbox_overlap() -> bool:
        return (
            max(a1[0], a2[0]) >= min(b1[0], b2[0])
            and max(b1[0], b2[0]) >= min(a1[0], a2[0])
            and max(a1[1], a2[1]) >= min(b1[1], b2[1])
            and max(b1[1], b2[1]) >= min(a1[1], a2[1])
        )

    if not _bbox_overlap():
        return False

    d1 = signed_side_of_line(a1, b1, b2)
    d2 = signed_side_of_line(a2, b1, b2)
    d3 = signed_side_of_line(b1, a1, a2)
    d4 = signed_side_of_line(b2, a1, a2)

    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and (
        (d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)
    ):
        return True

    # Collinear endpoint touches
    eps = 1e-6
    return abs(d1) < eps or abs(d2) < eps or abs(d3) < eps or abs(d4) < eps


def crossed_stop_line_in_direction(
    prev_point: Point2D,
    curr_point: Point2D,
    line_start: Point2D,
    line_end: Point2D,
    *,
    approach_side: str = "negative",
) -> bool:
    """
    Check whether a vehicle moved from the legal approach side across the
    calibrated stop-line onto the intersection side.

    approach_side:
      - 'negative': signed_side_of_line < 0 before crossing and > 0 after
      - 'positive': signed_side_of_line > 0 before crossing and < 0 after
      - 'any': any geometric segment crossing
    """
    if not segments_intersect(prev_point, curr_point, line_start, line_end):
        return False

    s_prev = signed_side_of_line(prev_point, line_start, line_end)
    s_curr = signed_side_of_line(curr_point, line_start, line_end)

    if approach_side == "negative":
        return s_prev < 0 and s_curr > 0
    if approach_side == "positive":
        return s_prev > 0 and s_curr < 0
    return s_prev != s_curr


def point_in_polygon(point: Point2D, polygon: Sequence[Point2D]) -> bool:
    """Return True if point lies inside or on the boundary of polygon."""
    if len(polygon) < 3:
        return False
    contour = np.array(polygon, dtype=np.float32).reshape((-1, 1, 2))
    dist = cv2.pointPolygonTest(contour, (float(point[0]), float(point[1])), False)
    return dist >= 0
