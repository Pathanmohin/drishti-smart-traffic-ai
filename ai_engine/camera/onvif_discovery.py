"""ONVIF camera discovery abstraction for future authorized LAN camera onboarding."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class DiscoveredONVIFCamera:
    """Metadata returned by ONVIF WS-Discovery."""

    host: str
    port: int
    xaddr: str
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    rtsp_profiles: tuple[str, ...] = ()


class BaseONVIFDiscovery(ABC):
    """Abstract discovery interface so ONVIF implementations can be plugged in safely."""

    @abstractmethod
    def discover(self, timeout_seconds: float = 3.0) -> List[DiscoveredONVIFCamera]:
        """Discover ONVIF-compatible cameras on an authorized traffic VLAN."""


class DisabledONVIFDiscovery(BaseONVIFDiscovery):
    """Safe default discovery adapter for local development without government LAN access."""

    def discover(self, timeout_seconds: float = 3.0) -> List[DiscoveredONVIFCamera]:
        """Return an empty list until authorized ONVIF network scanning is enabled."""
        return []
