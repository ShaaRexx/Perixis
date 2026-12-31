"""ASUS ROG & ASUS TUF Gaming Mouse hardware adapter (VID 0x0B05).

Supports popular ASUS ROG & TUF mice via open-source ASUS HID protocol (libratbag/OpenRGB):
- ROG Harpe Ace Aim Lab / Mini, ROG Gladius II / III / III Wireless AimPoint,
  ROG Keris Wireless / AimPoint / II Ace / II Origin, ROG Spatha X, ROG Chakram / X,
  ROG Strix Impact II / III Wireless, ROG Omni Receiver (0x1ACE),
  ASUS TUF Gaming M3 / M3 Gen II / M4 Air / M4 Wireless
- Live Battery % & Charging (cmd 0x12 0x07 on vendor page 0xFF01)
- Hardware writes disabled until per-model commands and acknowledgments are verified
- Windows Pointer Speed & Enhance Pointer Precision
- Strictly excludes internal ASUS laptop HIDI2C / N-Key / Aura controllers
"""
from __future__ import annotations

import threading
import time
from typing import Any

import hid

from core.device_base import BaseDevice, DeviceInfo, device_operation, drain_reports, require_write
from devices.wraith_w1 import (
    _get_windows_mouse_settings,
    _set_windows_enhance_precision,
    _set_windows_pointer_speed,
)

ASUS_VID = 0x0B05

# Known internal ASUS laptop / motherboard PIDs that must NEVER be treated as a mouse
ASUS_INTERNAL_EXCLUDED_PIDS = {
    0x19B6, 0x1866, 0x1869, 0x1854, 0x18C6, 0x193B, 0x1A30, 0x18F3, 0x19AF,
}

ASUS_MICE: dict[tuple[int, int], dict[str, str]] = {
    # --- ROG Harpe Ace ---
    (ASUS_VID, 0x1A96): {"id": "asus-harpe-ace", "name": "ASUS ROG Harpe Ace Aim Lab", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1A98): {"id": "asus-harpe-ace-w", "name": "ASUS ROG Harpe Ace Aim Lab (Wireless)", "brand": "ASUS ROG"},
    # --- ROG Gladius ---
    (ASUS_VID, 0x1A70): {"id": "asus-gladius3-ap", "name": "ASUS ROG Gladius III Wireless AimPoint", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1A72): {"id": "asus-gladius3-ap-w", "name": "ASUS ROG Gladius III Wireless AimPoint", "brand": "ASUS ROG"},
    (ASUS_VID, 0x197B): {"id": "asus-gladius3", "name": "ASUS ROG Gladius III", "brand": "ASUS ROG"},
    (ASUS_VID, 0x197D): {"id": "asus-gladius3-w", "name": "ASUS ROG Gladius III Wireless", "brand": "ASUS ROG"},
    (ASUS_VID, 0x197F): {"id": "asus-gladius3-w2", "name": "ASUS ROG Gladius III Wireless", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1847): {"id": "asus-gladius2", "name": "ASUS ROG Gladius II", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1877): {"id": "asus-gladius2-orig", "name": "ASUS ROG Gladius II Origin", "brand": "ASUS ROG"},
    # --- ROG Keris ---
    (ASUS_VID, 0x1B18): {"id": "asus-keris2-ace", "name": "ASUS ROG Keris II Ace", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1B1A): {"id": "asus-keris2-ace-w", "name": "ASUS ROG Keris II Ace (Wireless)", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1C0C): {"id": "asus-keris2-orig", "name": "ASUS ROG Keris II Origin", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1A66): {"id": "asus-keris-ap", "name": "ASUS ROG Keris Wireless AimPoint", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1A68): {"id": "asus-keris-ap-w", "name": "ASUS ROG Keris Wireless AimPoint", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1960): {"id": "asus-keris-w", "name": "ASUS ROG Keris Wireless", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1962): {"id": "asus-keris-w2", "name": "ASUS ROG Keris Wireless", "brand": "ASUS ROG"},
    # --- ROG Spatha / Chakram / Impact / Omni Receiver ---
    (ASUS_VID, 0x1977): {"id": "asus-spatha-x", "name": "ASUS ROG Spatha X", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1979): {"id": "asus-spatha-x-w", "name": "ASUS ROG Spatha X (Wireless)", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1A18): {"id": "asus-chakram-x", "name": "ASUS ROG Chakram X", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1A1A): {"id": "asus-chakram-x-w", "name": "ASUS ROG Chakram X (Wireless)", "brand": "ASUS ROG"},
    (ASUS_VID, 0x18E5): {"id": "asus-chakram", "name": "ASUS ROG Chakram", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1AE1): {"id": "asus-impact3-w", "name": "ASUS ROG Strix Impact III Wireless", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1AE3): {"id": "asus-impact3-w2", "name": "ASUS ROG Strix Impact III Wireless", "brand": "ASUS ROG"},
    (ASUS_VID, 0x18E1): {"id": "asus-impact2", "name": "ASUS ROG Strix Impact II", "brand": "ASUS ROG"},
    (ASUS_VID, 0x1ACE): {"id": "asus-rog-omni", "name": "ASUS ROG Omni Wireless Mouse", "brand": "ASUS ROG"},
    # --- ASUS TUF Gaming Mice ---
    (ASUS_VID, 0x19F7): {"id": "asus-tuf-m4-w", "name": "ASUS TUF Gaming M4 Wireless", "brand": "ASUS TUF"},
    (ASUS_VID, 0x19F9): {"id": "asus-tuf-m4-air", "name": "ASUS TUF Gaming M4 Air", "brand": "ASUS TUF"},
    (ASUS_VID, 0x1AA8): {"id": "asus-tuf-m3-g2", "name": "ASUS TUF Gaming M3 Gen II", "brand": "ASUS TUF"},
    (ASUS_VID, 0x1910): {"id": "asus-tuf-m3", "name": "ASUS TUF Gaming M3", "brand": "ASUS TUF"},
}


class AsusRogMouse(BaseDevice):
    """Hardware HID controller for ASUS ROG & ASUS TUF gaming mice."""

    def __init__(self, hid_path: bytes, vendor_id: int, product_id: int, meta: dict[str, str]):
        self.hid_path = hid_path
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.meta = meta
        self._known = (vendor_id, product_id) in ASUS_MICE
        self._lock = threading.Lock()
        self._dev: hid.device | None = None
        self._battery_ts = float("-inf")
        self._dpi_ts = float("-inf")
        self._dpi_slots = [400, 800, 1600, 3200]

    def _ensure_open(self) -> hid.device:
        if self._dev is None:
            dev = hid.device()
            dev.open_path(self.hid_path)
            dev.set_nonblocking(False)
            self._dev = dev
        return self._dev

    def close(self) -> None:
        with self._lock:
            self._close_hid_locked()

    def _rog_xfer(self, payload: list[int], timeout_ms: int = 260) -> list[int] | None:
        if not self._known or payload != [0x12, 0x07]:
            return None
        pkt = ([0x00] + list(payload) + [0] * 64)[:65]
        with self._lock:
            try:
                dev = self._ensure_open()
                drain_reports(dev, 65)
                require_write(dev.write(pkt), len(pkt))
                resp = dev.read(65, timeout_ms=timeout_ms)
                return list(resp) if resp else None
            except Exception:
                self._close_hid_locked()
                return None

    @device_operation
    def get_battery(self) -> dict[str, Any]:
        if time.monotonic() - self._battery_ts < 10:
            return dict(self._last_battery)
        battery = self._read_battery()
        if battery["available"]:
            self._last_battery = battery
            self._battery_ts = time.monotonic()
        return dict(battery)

    def _read_battery(self) -> dict[str, Any]:
        """Query ASUS ROG wireless mouse battery (cmd 0x12 0x07)."""
        resp = self._rog_xfer([0x12, 0x07])
        if resp and len(resp) >= 5 and resp[0] == 0x12 and resp[1] == 0x07:
            charging = resp[3] == 1
            pct = resp[4]
            if 0 < pct <= 100:
                return {"available": True, "percent": pct, "charging": charging}
        return {"available": False, "percent": None, "charging": False}

    # Neither the polling/slot selector nor flash acknowledgments are verified.
    hw_write_verified = False

    def read_dpi_slots(self) -> list[dict[str, int]]:
        # Compatibility layout only. No verified DPI read exists for this adapter.
        if time.monotonic() - self._dpi_ts >= 12:
            self._dpi_slots = [400, 800, 1600, 3200]
            self._dpi_ts = time.monotonic()
        return [{"slot": i, "dpi": value} for i, value in enumerate(self._dpi_slots)]

    @device_operation
    def set_dpi_slot(self, stage: int, dpi: int) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def switch_dpi_slot(self, stage: int) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_dpi(self, dpi: int) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_polling_rate(self, hz: int) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_lod(self, lod_mm: float) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_debounce(self, ms: int) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_motion_sync(self, enabled: bool) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_ripple(self, enabled: bool) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_angle_snap(self, enabled: bool) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_sleep_timer(self, seconds: int) -> dict[str, Any]:
        return {"ok": False, "error": "HID_UNVERIFIED"}

    @device_operation
    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        _set_windows_pointer_speed(speed)
        return {"ok": True, **_get_windows_mouse_settings()}

    @device_operation
    def set_enhance_precision(self, enhance: bool) -> dict[str, Any]:
        _set_windows_enhance_precision(enhance)
        return {"ok": True, **_get_windows_mouse_settings()}

    def get_info(self) -> DeviceInfo:
        return DeviceInfo(
            id=self.meta["id"],
            name=self.meta["name"],
            brand=self.meta["brand"],
            category="mouse",
            vendor_id=self.vendor_id,
            product_id=self.product_id,
            connected=True,
            capabilities=["pointer_speed", "enhance_precision"] + (["battery"] if self._known else []),
            extra={"hw_write_verified": self.hw_write_verified, "family": "asus_rog_mouse"},
        )

    @device_operation
    def get_state(self) -> dict[str, Any]:
        win_cfg = _get_windows_mouse_settings()
        return {
            "capabilities": self.get_info().capabilities,
            "id": self.meta["id"],
            "name": self.meta["name"],
            "brand": self.meta["brand"],
            "family": "asus_rog_mouse",
            "hw_write_verified": self.hw_write_verified,
            "battery": self.get_battery(),
            "dpi": None,
            "dpi_verified": False,
            "dpi_slots": self.read_dpi_slots(),
            "pointer_speed": win_cfg["pointer_speed"],
            "enhance_precision": win_cfg["enhance_precision"],
        }

    @classmethod
    def detect_all(cls, interfaces=None) -> list[AsusRogMouse]:
        found: list[AsusRogMouse] = []
        seen: set[tuple[int, int]] = set()
        by_pair: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for d in (hid.enumerate() if interfaces is None else interfaces):
            if d["vendor_id"] == ASUS_VID:
                by_pair.setdefault((d["vendor_id"], d["product_id"]), []).append(d)

        for key, ifaces in by_pair.items():
            if key in seen:
                continue
            vid, pid = key
            if pid in ASUS_INTERNAL_EXCLUDED_PIDS:
                continue
            # Never claim internal I2C/SPI laptop controllers
            if any(x.get("bus_type") in (3, 4) for x in ifaces):
                continue

            vendor_iface = (
                next((x for x in ifaces if x["usage_page"] == 0xFF01), None)
                or next((x for x in ifaces if x["usage_page"] >= 0xFF00), None)
            )
            if vendor_iface is None:
                continue

            if key in ASUS_MICE:
                seen.add(key)
                found.append(cls(vendor_iface["path"], vid, pid, ASUS_MICE[key]))
                continue

            # Wildcard for newer ASUS ROG / TUF external USB mice
            prod = next((x.get("product_string") for x in ifaces if x.get("product_string")), "") or ""
            low = prod.lower()
            if any(w in low for w in ("hidi2c", "aura", "motherboard", "keyboard", "azoth", "falchion", "scope", "flare", "delta", "pelta", "headset", "strix go")):
                continue
            has_mouse_usage = any(x["usage_page"] == 0x0001 and x["usage"] == 0x0002 for x in ifaces)
            has_kb_usage = any(x["usage_page"] == 0x0001 and x["usage"] == 0x0006 for x in ifaces)
            if has_mouse_usage and (not has_kb_usage or "mouse" in low or "rog" in low or "tuf" in low):
                brand = "ASUS TUF" if "tuf" in low else "ASUS ROG"
                meta = {
                    "id": f"asus-mouse-{pid:04x}",
                    "name": prod.strip() or f"{brand} Mouse",
                    "brand": brand,
                }
                seen.add(key)
                found.append(cls(vendor_iface["path"], vid, pid, meta))

        return found
