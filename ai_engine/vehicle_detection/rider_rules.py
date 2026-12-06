"""Rider association and triple-riding violation heuristics for two-wheelers."""

from dataclasses import dataclass
from typing import List

from ai_engine.core.geometry import BoundingBox, VehicleClass


@dataclass(frozen=True)
class TripleRidingAssessment:
    """Result of matching person detections onto a two-wheeler bounding box."""

    rider_count: int
    is_triple_riding: bool


def assess_triple_riding(
    vehicle_class: VehicleClass,
    vehicle_bbox: BoundingBox,
    person_boxes: List[BoundingBox],
) -> TripleRidingAssessment:
    """Count riders overlapping a two-wheeler and flag >= 3 simultaneous riders."""
    if vehicle_class not in (VehicleClass.MOTORCYCLE, VehicleClass.SCOOTER):
        return TripleRidingAssessment(rider_count=0, is_triple_riding=False)
    if not person_boxes:
        return TripleRidingAssessment(rider_count=0, is_triple_riding=False)

    vw = max(1.0, vehicle_bbox.width)
    vh = max(1.0, vehicle_bbox.height)
    zone_x1 = vehicle_bbox.x1 - vw * 0.15
    zone_x2 = vehicle_bbox.x2 + vw * 0.15
    zone_y1 = vehicle_bbox.y1 - vh * 0.75
    zone_y2 = vehicle_bbox.y2 + vh * 0.10

    riders = 0
    for p in person_boxes:
        px = (p.x1 + p.x2) * 0.5
        py = (p.y1 + p.y2) * 0.5
        if zone_x1 <= px <= zone_x2 and zone_y1 <= py <= zone_y2:
            riders += 1

    return TripleRidingAssessment(rider_count=riders, is_triple_riding=riders >= 3)
