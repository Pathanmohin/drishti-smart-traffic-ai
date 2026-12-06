"""Fine calculation and official printable E-Challan PDF generator."""

from typing import Optional

from app.schemas.violations import ViolationDetailResponse
from app.services.pdf_export import build_simple_pdf_report

DEFAULT_FINES_INR: dict[str, int] = {
    "no_helmet": 1000,
    "no_seatbelt": 1000,
    "red_light": 1000,
    "zebra_crossing": 500,
    "triple_riding": 1000,
    "wrong_side": 5000,
    "tampered_plate": 5000,
    "illegal_parking": 500,
    "other": 500,
}


def compute_fine_inr(violation_type: str, prior_violations: int = 0) -> int:
    """Compute statutory fine in INR with 2x repeat-offender multiplier."""
    base = DEFAULT_FINES_INR.get(violation_type.strip().lower(), 500)
    if prior_violations >= 2:
        return base * 2
    return base


def build_echallan_pdf(detail: ViolationDetailResponse) -> bytes:
    """Render an official printable A4 E-Challan receipt PDF for a violation."""
    meta = detail.metadata_json or {}
    prior_count = int(meta.get("past_violation_count", 0) or 0)
    fine_inr = int(meta.get("fine_amount_inr") or compute_fine_inr(detail.violation_type, prior_count))
    gps_lat = meta.get("latitude")
    gps_lng = meta.get("longitude")
    gps_text = (
        f"{gps_lat}, {gps_lng}"
        if gps_lat is not None and gps_lng is not None
        else "Camera Fixed Coordinates"
    )
    checksum = detail.evidence.checksum if detail.evidence else "N/A"
    appeal_info = meta.get("citizen_appeal") or {}

    lines = [
        f"E-CHALLAN REF CODE  : {detail.reference_code}",
        f"ISSUE DATE / TIME   : {detail.detected_at.isoformat()}",
        f"ISSUING AUTHORITY   : Jaipur Traffic Police (Drishti Smart Traffic AI)",
        "",
        "--- VEHICLE & REGISTRATION DETAILS ---",
        f"REGISTRATION NUMBER : {detail.registration_number or 'PENDING VERIFICATION'}",
        f"VEHICLE TYPE        : {(detail.vehicle_type or 'UNKNOWN').upper()}",
        f"REPEAT OFFENDER     : {'YES (2x Penalty)' if prior_count >= 2 else 'NO'}",
        "",
        "--- OFFENCE & PENALTY DETAILS ---",
        f"VIOLATION TYPE      : {detail.violation_type.replace('_', ' ').upper()}",
        f"DETECTION SOURCE    : {detail.camera_name or '-'} ({detail.camera_location or '-'})",
        f"GPS LOCATION        : {gps_text}",
        f"AI CONFIDENCE       : {round(detail.confidence * 100)}%",
        f"STATUTORY FINE      : INR {fine_inr}",
        "",
        "--- REVIEW & CHALLAN STATUS ---",
        f"REVIEW STATUS       : {detail.review_status.upper()}",
        f"CHALLAN STATUS      : {detail.challan_status.upper()}",
        f"APPEAL STATUS       : {str(appeal_info.get('status', 'NONE')).upper()}",
        "",
        "--- CRYPTOGRAPHIC EVIDENCE INTEGRITY ---",
        f"EVIDENCE ID         : {detail.evidence_id or 'N/A'}",
        f"SHA-256 CHECKSUM    : {checksum[:48]}",
        f"PORTAL VERIFY CODE  : #/citizen-portal?plate={detail.registration_number or detail.reference_code}",
    ]
    return build_simple_pdf_report("DRISHTI E-CHALLAN NOTICE", lines)
