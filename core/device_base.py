"""Base abstractions for pluggable peripheral devices and capabilities."""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from functools import wraps
from typing import Any

from core.support import describe


def confirm_readback(matches, delays=(0, 0.06, 0.15)):
    """Bound the response window without repeating a hardware write."""
    for delay in delays:
        if delay:
            time.sleep(delay)
        if matches():
            return True
    return False


def device_operation(fn):
    """Normalize public driver failures at the boundary used by the JS bridge."""
    @wraps(fn)
    def checked(self, *args, **kwargs):
        try:
            result = fn(self, *args, **kwargs)
        except Exception as exc:
            result = {"ok": False, "error": str(exc) or "HID_IO_FAILED"}
        if fn.__name__ == "get_battery":
            result.setdefault("available", False)
            result.setdefault("percent", None)
            result.setdefault("charging", False)
            if not result["available"] and not (result.get("wired") or result.get("wireless_receiver")):
                result["ok"] = False
        if result.get("ok") is False:
            result.setdefault("error", "HID_IO_FAILED")
        return result
    return checked


def cached_battery(fn):
    """Share a successful reading for 10 s across all consumers of this adapter.

    DeviceManager.device_lock serializes access. A rescan creates new adapters.
    W1 already maintains its own live input report, so it needs no second cache.
    """
    @wraps(fn)
    def read(self):
        now = time.monotonic()
        sample = getattr(self, "_battery_sample", None)
        if sample and now - sample[0] < 10:
            return dict(sample[1])
        self._battery_sample = None
        value = fn(self)
        pct = value.get("percent")
        if value.get("available") and value.get("ok", True):
            coarse = pct is None and value.get("level") in ("empty", "low", "medium", "full")
            if not coarse and (type(pct) not in (int, float) or not 0 <= pct <= 100):
                return {**value, "available": False, "percent": None, "ok": False}
            self._battery_sample = (now, dict(value))
        return value
    return read


def device_read(fn):
    """Preserve scalar/list success values and surface missing or invalid replies."""
    @wraps(fn)
    def checked(*args, **kwargs):
        try:
            value = fn(*args, **kwargs)
            if value is not None and value != []:
                return value
        except Exception as exc:
            return {"ok": False, "error": str(exc) or "HID_READ_FAILED"}
        return {"ok": False, "error": "HID_READ_FAILED"}
    return checked


def drain_reports(dev, length: int) -> None:
    """Bound stale input draining on devices with continuous input reports."""
    dev.set_nonblocking(True)
    try:
        for _ in range(32):
            if not dev.read(length):
                return
    finally:
        dev.set_nonblocking(False)


def require_write(count: int, expected: int) -> None:
    if count != expected:
        raise OSError("HID_WRITE_FAILED")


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
            "support": describe(self.category, self.capabilities, (self.vendor_id, self.product_id)),
        }


class BaseDevice(ABC):
    """Abstract base class that every device adapter implements."""

    def _close_hid_locked(self):
        """Release the current handle while the driver owns its I/O lock."""
        handle, self._dev = self._dev, None
        if handle is not None:
            try:
                handle.close()
            except Exception:
                pass

    def supports(self, capability: str) -> bool:
        return capability in self.get_info().capabilities

    @abstractmethod
    def get_info(self) -> DeviceInfo:
        """Return static + connection metadata for this device."""

    @abstractmethod
    def get_state(self) -> dict[str, Any]:
        """Return live state (battery, RGB, sidetone, DPI, etc.)."""

    def close(self) -> None:
        """Release any open HID/OS handles."""
        return None
