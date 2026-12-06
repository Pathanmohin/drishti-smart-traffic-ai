"""Indian vehicle registration plate normalization across RTO, BH, Diplomatic, Military & Temp formats."""

from dataclasses import dataclass
import re
from typing import Optional

from ai_engine.number_plate.indian_registry import STATE_NAMES, lookup_rto_details

# 1. Standard State RTO: RJ14CJ4151, RJ14A1234, DL01AB1234, RJ60AB1234
STANDARD_PLATE_RE = re.compile(r"^([A-Z]{2})([0-9]{1,2})([A-Z]{1,3})([0-9]{4})$")
# 2. Bharat (BH) series: 22BH1234AB
BH_PLATE_RE = re.compile(r"^[0-9]{2}BH[0-9]{4}[A-Z]{1,2}$")
# 3. Diplomatic: 199CD1234, 199CC5678, 12UN345
DIPLOMATIC_PLATE_RE = re.compile(r"^[0-9]{1,3}(CD|CC|UN)[0-9]{1,4}$")
# 4. Military: 25A123456, 26B654321 (strictly 2 year digits 10-39 + letter + 6 digits, avoiding partial RTO matches like 01C06187)
MILITARY_PLATE_RE = re.compile(r"^(?:1[0-9]|2[0-9]|3[0-9])[A-Z][0-9]{6}[A-Z]?$")
# 5. Temporary / Trade Certificate: RJ14TEMP1234, RJ14TC1234
TEMP_TC_PLATE_RE = re.compile(r"^([A-Z]{2})([0-9]{1,2})(TEMP|TC)([0-9]{4})$")

ALNUM_CLEAN_RE = re.compile(r"[^A-Z0-9]")

DIGIT_FROM_ALPHA = {
    "O": "0",
    "Q": "0",
    "D": "0",
    "I": "1",
    "L": "1",
    "Z": "2",
    "S": "5",
    "G": "6",
    "B": "8",
}
ALPHA_FROM_DIGIT = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B"}


@dataclass(frozen=True)
class PlateNormalizationResult:
    """Normalized Indian plate with format classification and RTO metadata."""

    raw_text: str
    normalized_text: str
    is_valid_indian_format: bool
    format_type: str  # standard, bh_series, diplomatic, military, temporary, trade_certificate, unrecognized
    state_name: Optional[str] = None
    rto_office: Optional[str] = None


def _fix_char_as_digit(ch: str) -> str:
    return DIGIT_FROM_ALPHA.get(ch, ch)


def _fix_char_as_alpha(ch: str) -> str:
    return ALPHA_FROM_DIGIT.get(ch, ch)


def _strip_ind_prefix(cleaned: str) -> str:
    if cleaned.startswith("IND") and len(cleaned) >= 10:
        return cleaned[3:]
    return cleaned


def normalize_indian_plate(raw_text: str) -> PlateNormalizationResult:
    """
    Normalize OCR output for Indian registration plates.

    Handles spaces/hyphens, drops 'IND' hologram prefix, and corrects common
    character/digit OCR confusions in fixed positional slots ONLY when total
    character structure matches a valid Indian format. Never fabricates missing
    characters on incomplete plates (e.g. 'RJ14 AB 12' stays invalid).
    """
    cleaned = _strip_ind_prefix(ALNUM_CLEAN_RE.sub("", (raw_text or "").upper()))
    if not cleaned:
        return PlateNormalizationResult(
            raw_text=raw_text,
            normalized_text="",
            is_valid_indian_format=False,
            format_type="unrecognized",
        )

    # 1. Temporary / Trade Certificate (e.g., RJ14TEMP1234, RJ14TC1234)
    m_temp = TEMP_TC_PLATE_RE.match(cleaned)
    if m_temp and m_temp.group(1) in STATE_NAMES:
        rto = lookup_rto_details(cleaned)
        fmt = "temporary" if m_temp.group(3) == "TEMP" else "trade_certificate"
        return PlateNormalizationResult(
            raw_text=raw_text,
            normalized_text=cleaned,
            is_valid_indian_format=True,
            format_type=fmt,
            state_name=rto.state_name if rto else None,
            rto_office=rto.rto_office if rto else None,
        )

    # 2. Bharat (BH) series: 2 digits + BH + 4 digits + 1-2 letters (length 9-10)
    if len(cleaned) in (9, 10) and cleaned[2:4] in ("BH", "8H", "B4"):
        chars = list(cleaned)
        chars[0] = _fix_char_as_digit(chars[0])
        chars[1] = _fix_char_as_digit(chars[1])
        chars[2] = "B"
        chars[3] = "H"
        for i in range(4, 8):
            chars[i] = _fix_char_as_digit(chars[i])
        for i in range(8, len(chars)):
            chars[i] = _fix_char_as_alpha(chars[i])
        candidate = "".join(chars)
        if BH_PLATE_RE.match(candidate):
            return PlateNormalizationResult(
                raw_text=raw_text,
                normalized_text=candidate,
                is_valid_indian_format=True,
                format_type="bh_series",
                state_name="Bharat Series (All India)",
            )

    # 3. Diplomatic plates (199CD1234, 199CC5678)
    if DIPLOMATIC_PLATE_RE.match(cleaned):
        return PlateNormalizationResult(
            raw_text=raw_text,
            normalized_text=cleaned,
            is_valid_indian_format=True,
            format_type="diplomatic",
            state_name="Diplomatic Corps",
        )

    # 4. Military plates (25A123456)
    if MILITARY_PLATE_RE.match(cleaned):
        return PlateNormalizationResult(
            raw_text=raw_text,
            normalized_text=cleaned,
            is_valid_indian_format=True,
            format_type="military",
            state_name="Defence / Military",
        )

    # 5. Standard Indian State RTO plate (9-11 chars typical: RJ14A1234 .. RJ14ABC1234, plus 1-digit old RTO 8 chars)
    if 8 <= len(cleaned) <= 11:
        chars = list(cleaned)
        chars[0] = _fix_char_as_alpha(chars[0])
        chars[1] = _fix_char_as_alpha(chars[1])
        # Last 4 characters are digits
        for i in range(len(chars) - 4, len(chars)):
            chars[i] = _fix_char_as_digit(chars[i])

        # Try 2-digit RTO code first (positions 2,3) -> series letters -> 4 digits
        c_two = list(chars)
        c_two[2] = _fix_char_as_digit(c_two[2])
        c_two[3] = _fix_char_as_digit(c_two[3])
        for i in range(4, len(c_two) - 4):
            c_two[i] = _fix_char_as_alpha(c_two[i])
        cand_two = "".join(c_two)
        m_two = STANDARD_PLATE_RE.match(cand_two)
        if m_two and m_two.group(1) in STATE_NAMES:
            rto = lookup_rto_details(cand_two)
            return PlateNormalizationResult(
                raw_text=raw_text,
                normalized_text=cand_two,
                is_valid_indian_format=True,
                format_type="standard",
                state_name=rto.state_name if rto else None,
                rto_office=rto.rto_office if rto else None,
            )

        # Fallback: exact 1-digit RTO match without aggressive digit rewrites
        m_raw = STANDARD_PLATE_RE.match(cleaned)
        if m_raw and m_raw.group(1) in STATE_NAMES:
            rto = lookup_rto_details(cleaned)
            return PlateNormalizationResult(
                raw_text=raw_text,
                normalized_text=cleaned,
                is_valid_indian_format=True,
                format_type="standard",
                state_name=rto.state_name if rto else None,
                rto_office=rto.rto_office if rto else None,
            )

    return PlateNormalizationResult(
        raw_text=raw_text,
        normalized_text=cleaned,
        is_valid_indian_format=False,
        format_type="unrecognized",
    )
