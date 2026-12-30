"""Base abstractions for pluggable peripheral devices and capabilities."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DeviceInfo:
    id: str
    name: str
    brand: str
    category: str  # "headset" | "mouse" | "keyboard" | "other"
    vendor_id: int
    product_id: int
    connected: bool = True
    capabilities: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "brand": self.brand,
            "category": self.category,
            "vendor_id": f"0x{self.vendor_id:04X}",
            "product_id": f"0x{self.product_id:04X}",
            "connected": self.connected,
            "capabilities": self.capabilities,
            "extra": self.extra,
        }


class BaseDevice(ABC):
    """Abstract base class that every device adapter implements."""

    @abstractmethod
    def get_info(self) -> DeviceInfo:
        """Return static + connection metadata for this device."""

    @abstractmethod
    def get_state(self) -> dict[str, Any]:
        """Return live state (battery, RGB, sidetone, DPI, etc.)."""

    def close(self) -> None:
        """Release any open HID/OS handles."""
        return None
