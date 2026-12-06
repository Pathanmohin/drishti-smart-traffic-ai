"""
Government integration adapters (VAHAN & e-Challan).

IMPORTANT COMPLIANCE NOTICE:
- Never scrape government portals or bypass official authentication.
- In local development, only MockVahanAdapter and SimulatedEChallanAdapter run.
- Production connections require formal written government authorization,
  approved API gateways, NIC/MoRTH certificates, and security audit sign-off.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
import uuid

from app.core.config import get_settings


@dataclass(frozen=True)
class VahanVehicleRecord:
    """Normalized vehicle registration details returned by an authorized VAHAN adapter."""

    registration_number: str
    vehicle_class: str
    make_model: str
    fuel_type: str
    registration_rto: str
    is_simulated: bool


@dataclass(frozen=True)
class EChallanResult:
    """Result of submitting an approved violation to an e-Challan interface."""

    challan_reference: str
    challan_status: str  # simulated_issued, pending_submission, issued
    is_simulated: bool
    submitted_at: datetime
    message: str


class BaseVahanAdapter(ABC):
    """Interface for future authorized VAHAN registration verification."""

    @abstractmethod
    async def lookup_vehicle(self, registration_number: str) -> Optional[VahanVehicleRecord]:
        """Look up vehicle registration metadata for an authorized review."""


class MockVahanAdapter(BaseVahanAdapter):
    """Local sandbox adapter returning clearly marked simulated Jaipur RTO data."""

    async def lookup_vehicle(self, registration_number: str) -> Optional[VahanVehicleRecord]:
        settings = get_settings()
        if settings.ENABLE_REAL_VAHAN_API:
            raise RuntimeError(
                "Real VAHAN API integration requires authorized government gateway configuration."
            )
        clean = registration_number.strip().upper()
        if not clean:
            return None
        rto_code = clean[:4] if len(clean) >= 4 else "RJ14"
        return VahanVehicleRecord(
            registration_number=clean,
            vehicle_class="Simulated Vehicle",
            make_model="Simulated Local Dev Record",
            fuel_type="PETROL",
            registration_rto=f"{rto_code} (Jaipur Sandbox)",
            is_simulated=True,
        )


class BaseEChallanAdapter(ABC):
    """Interface for future authorized government e-Challan submission."""

    @abstractmethod
    async def submit_approved_violation(
        self,
        *,
        violation_id: uuid.UUID,
        reference_code: str,
        violation_type: str,
        registration_number: Optional[str],
    ) -> EChallanResult:
        """Submit an officer-approved violation to the e-Challan workflow."""


class SimulatedEChallanAdapter(BaseEChallanAdapter):
    """Safe development adapter that never issues real government challans."""

    async def submit_approved_violation(
        self,
        *,
        violation_id: uuid.UUID,
        reference_code: str,
        violation_type: str,
        registration_number: Optional[str],
    ) -> EChallanResult:
        settings = get_settings()
        if settings.ENABLE_REAL_ECHALLAN_API:
            raise RuntimeError(
                "Real e-Challan API submission is disabled until formal government authorization."
            )
        sim_ref = f"SIM-CH-{reference_code}"
        return EChallanResult(
            challan_reference=sim_ref,
            challan_status="simulated_issued",
            is_simulated=True,
            submitted_at=datetime.now(timezone.utc),
            message=(
                f"Simulated challan generated in dev mode for {violation_type} "
                f"(plate={registration_number or 'UNVERIFIED'})."
            ),
        )
