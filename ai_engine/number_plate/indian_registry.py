"""Master registry of Indian state codes, RTO offices, and plate format rules."""

from dataclasses import dataclass
from typing import Dict, Optional

# Official Indian State & UT registration prefixes
STATE_NAMES: Dict[str, str] = {
    "AN": "Andaman & Nicobar",
    "AP": "Andhra Pradesh",
    "AR": "Arunachal Pradesh",
    "AS": "Assam",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "CH": "Chandigarh",
    "DD": "Daman & Diu",
    "DL": "Delhi",
    "DN": "Dadra & Nagar Haveli",
    "GA": "Goa",
    "GJ": "Gujarat",
    "HP": "Himachal Pradesh",
    "HR": "Haryana",
    "JH": "Jharkhand",
    "JK": "Jammu & Kashmir",
    "KA": "Karnataka",
    "KL": "Kerala",
    "LA": "Ladakh",
    "LD": "Lakshadweep",
    "MH": "Maharashtra",
    "ML": "Meghalaya",
    "MN": "Manipur",
    "MP": "Madhya Pradesh",
    "MZ": "Mizoram",
    "NL": "Nagaland",
    "OD": "Odisha",
    "PB": "Punjab",
    "PY": "Puducherry",
    "RJ": "Rajasthan",
    "SK": "Sikkim",
    "TN": "Tamil Nadu",
    "TR": "Tripura",
    "TS": "Telangana",
    "UK": "Uttarakhand",
    "UP": "Uttar Pradesh",
    "WB": "West Bengal",
}

# Major RTO office lookup (Rajasthan complete key hubs + major Indian metros)
RTO_OFFICES: Dict[str, str] = {
    # Rajasthan
    "RJ01": "Ajmer RTO",
    "RJ02": "Alwar RTO",
    "RJ03": "Banswara DTO",
    "RJ04": "Barmer DTO",
    "RJ05": "Bharatpur RTO",
    "RJ06": "Bhilwara DTO",
    "RJ07": "Bikaner RTO",
    "RJ08": "Bundi DTO",
    "RJ09": "Chittorgarh RTO",
    "RJ10": "Churu DTO",
    "RJ11": "Dholpur DTO",
    "RJ12": "Dungarpur DTO",
    "RJ13": "Sri Ganganagar DTO",
    "RJ14": "Jaipur (South/Central) RTO",
    "RJ15": "Jaisalmer DTO",
    "RJ16": "Jalore DTO",
    "RJ17": "Jhalawar DTO",
    "RJ18": "Jhunjhunu DTO",
    "RJ19": "Jodhpur RTO",
    "RJ20": "Kota RTO",
    "RJ21": "Nagaur DTO",
    "RJ22": "Pali RTO",
    "RJ23": "Sikar RTO",
    "RJ24": "Sirohi DTO",
    "RJ25": "Sawai Madhopur DTO",
    "RJ26": "Tonk DTO",
    "RJ27": "Udaipur RTO",
    "RJ28": "Baran DTO",
    "RJ29": "Dausa RTO",
    "RJ30": "Rajsamand DTO",
    "RJ31": "Hanumangarh DTO",
    "RJ32": "Kotputli DTO",
    "RJ33": "Ramganj Mandi DTO",
    "RJ34": "Karauli DTO",
    "RJ35": "Pratapgarh DTO",
    "RJ36": "Beawar DTO",
    "RJ37": "Didwana DTO",
    "RJ38": "Abu Road DTO",
    "RJ39": "Balotra DTO",
    "RJ40": "Bhiwadi DTO",
    "RJ41": "Chomu DTO",
    "RJ42": "Kishangarh DTO",
    "RJ43": "Phalodi DTO",
    "RJ44": "Sujangarh DTO",
    "RJ45": "Jaipur (North/Jagatpura) RTO",
    "RJ46": "Bhinmal DTO",
    "RJ47": "Dudu DTO",
    "RJ48": "Kekri DTO",
    "RJ49": "Nohar DTO",
    "RJ50": "Nokha DTO",
    "RJ51": "Shahpura (Bhilwara) DTO",
    "RJ52": "Shahpura (Jaipur) DTO",
    "RJ53": "Khetri DTO",
    "RJ59": "Jaipur Rural DTO",
    "RJ60": "Jaipur (Jhotwara/West) DTO",
    # Major Indian Metros
    "DL01": "Delhi North (Mall Road)",
    "DL02": "Delhi New Delhi (Tilak Marg)",
    "DL03": "Delhi South (Sheikh Sarai)",
    "DL04": "Delhi West (Janakpuri)",
    "HR26": "Gurugram (North) RTA",
    "HR51": "Faridabad RTA",
    "UP16": "Noida (Gautam Buddha Nagar) ARTO",
    "UP32": "Lucknow RTO",
    "MH01": "Mumbai South (Tardeo) RTO",
    "MH02": "Mumbai West (Andheri) RTO",
    "MH12": "Pune RTO",
    "GJ01": "Ahmedabad RTO",
    "CH01": "Chandigarh RLA",
    "KA03": "Bengaluru East (Indiranagar) RTO",
    "TN01": "Chennai Central RTO",
    "TS09": "Hyderabad Central RTA",
    "AP09": "Vijayawada / AP Transport",
    "MP04": "Bhopal RTO",
    "BR01": "Patna DTO",
    "WB02": "Kolkata (Beltala) RTO",
    "KL01": "Thiruvananthapuram RTO",
    "HP01": "Shimla (Statewide Taxi/State) RTO",
    "UK07": "Dehradun RTO",
    "AS01": "Guwahati (Kamrup) DTO",
    "OD02": "Bhubaneswar RTO",
}


@dataclass(frozen=True)
class RTODetails:
    """Decoded Indian state and RTO metadata for a registration prefix."""

    state_code: str
    state_name: str
    rto_code: str
    rto_office: Optional[str]


def lookup_rto_details(normalized_plate: str) -> Optional[RTODetails]:
    """Decode state and RTO office from a normalized Indian plate string."""
    if len(normalized_plate) < 4:
        return None
    state_code = normalized_plate[:2]
    state_name = STATE_NAMES.get(state_code)
    if state_name is None:
        return None

    rto_code = normalized_plate[:4]
    if not rto_code[2:4].isdigit():
        return RTODetails(
            state_code=state_code,
            state_name=state_name,
            rto_code=state_code,
            rto_office=None,
        )

    return RTODetails(
        state_code=state_code,
        state_name=state_name,
        rto_code=rto_code,
        rto_office=RTO_OFFICES.get(rto_code),
    )
