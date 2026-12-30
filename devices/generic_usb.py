"""Universal fallback adapter for manually added or newly discovered USB HID devices.

Supports:
- Generic Headset: Windows CoreAudio output/mic volume & mute + optional HID++ battery probe
- Generic Mouse: Windows pointer speed & Enhance Pointer Precision
- Generic Keyboard: Software Game Mode (Win-key lock) & media shortcuts
"""
from __future__ import annotations

import ctypes
from typing import Any

import hid

from core.audio_manager import AudioManager
from core.device_base import BaseDevice, DeviceInfo
from devices.generic_keyboard import WinKeyBlocker, send_media_key
from devices.wraith_w1 import (
    _get_windows_mouse_settings,
    _set_windows_enhance_precision,
    _set_windows_pointer_speed,
)


def probe_usb_protocol(vendor_id: int, product_id: int) -> dict[str, Any]:
    """Inspect a connected USB VID:PID and test whether it speaks Logitech HID++ 2.0 or vendor HID."""
    interfaces = [
        d for d in hid.enumerate(vendor_id)
        if d["product_id"] == product_id
    ]
    if not interfaces:
        return {"connected": False, "protocol_guess": "disconnected", "interfaces": []}

    has_hidpp = any(d["usage_page"] == 0xFF43 for d in interfaces)
    has_vendor = any(d["usage_page"] >= 0xFF00 for d in interfaces)
    has_mouse = any(d["usage_page"] == 0x0001 and d["usage"] == 0x0002 for d in interfaces)
    has_kbd = any(d["usage_page"] == 0x0001 and d["usage"] == 0x0006 for d in interfaces)
    has_audio_ctrl = any(d["usage_page"] in (0x000B, 0x000C) for d in interfaces)

    if has_hidpp and vendor_id == 0x046D:
        proto = "logitech_hidpp"
        proto_label = "Logitech HID++ 2.0 (Pil / RGB / Özellik Keşfi destekli)"
    elif has_vendor:
        proto = "vendor_hid"
        proto_label = "Özel Vendor HID (Genel kontroller + HID geliştirici raporu)"
    else:
        proto = "standard_hid"
        proto_label = "Standart USB HID (Genel sistem kontrolleri)"

    if has_mouse and not has_kbd:
        cat_guess = "mouse"
    elif has_kbd and not has_mouse:
        cat_guess = "keyboard"
    elif has_audio_ctrl:
        cat_guess = "headset"
    else:
        cat_guess = "other"

    summary_ifaces = [
        {
            "interface": d["interface_number"],
            "usage_page": f"0x{d['usage_page']:04X}",
            "usage": f"0x{d['usage']:04X}",
            "product": (d.get("product_string") or "").strip(),
            "manufacturer": (d.get("manufacturer_string") or "").strip(),
        }
        for d in interfaces
    ]

    return {
        "connected": True,
        "vid": f"0x{vendor_id:04X}",
        "pid": f"0x{product_id:04X}",
        "protocol_guess": proto,
        "protocol_label": proto_label,
        "category_guess": cat_guess,
        "interface_count": len(interfaces),
        "interfaces": summary_ifaces,
    }


class GenericUSBDevice(BaseDevice):
    """Pluggable generic adapter for manually added or catalog-matched standard peripherals."""

    def __init__(
        self,
        device_id: str,
        name: str,
        brand: str,
        category: str,
        vendor_id: int,
        product_id: int,
        protocol: str = "generic",
    ):
        self.device_id = device_id
        self.name = name
        self.brand = brand
        self.category = category
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.protocol = protocol
        self.audio = AudioManager(name) if category == "headset" else None
        self.win_blocker = WinKeyBlocker() if category == "keyboard" else None

    def get_info(self) -> DeviceInfo:
        caps = ["generic"]
        if self.category == "headset":
            caps.append("audio")
        elif self.category == "mouse":
            caps.extend(["pointer_speed", "enhance_precision"])
        elif self.category == "keyboard":
            caps.extend(["game_mode", "media_keys"])
        return DeviceInfo(
            id=self.device_id,
            name=self.name,
            brand=self.brand,
            category=self.category,
            vendor_id=self.vendor_id,
            product_id=self.product_id,
            connected=True,
            capabilities=caps,
            extra={"protocol": self.protocol, "manual": True},
        )

    def get_state(self) -> dict[str, Any]:
        base: dict[str, Any] = {
            "id": self.device_id,
            "name": self.name,
            "brand": self.brand,
            "category": self.category,
            "protocol": self.protocol,
            "connected": True,
        }
        if self.category == "headset" and self.audio:
            base["audio"] = self.audio.get_audio_state()
        elif self.category == "mouse":
            win_cfg = _get_windows_mouse_settings()
            base["pointer_speed"] = win_cfg["pointer_speed"]
            base["enhance_precision"] = win_cfg["enhance_precision"]
        elif self.category == "keyboard" and self.win_blocker:
            base["win_key_lock"] = self.win_blocker.enabled
        return base

    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        return {"ok": True, "pointer_speed": _set_windows_pointer_speed(speed)}

    def set_enhance_precision(self, enabled: bool) -> dict[str, Any]:
        return {"ok": True, "enhance_precision": _set_windows_enhance_precision(enabled)}

    def set_win_key_lock(self, enabled: bool) -> dict[str, Any]:
        if not self.win_blocker:
            return {"ok": False}
        return {"ok": True, "win_key_lock": self.win_blocker.set_enabled(enabled)}

    def trigger_media(self, action: str) -> dict[str, Any]:
        return {"ok": send_media_key(action), "action": action}

    def close(self) -> None:
        if self.win_blocker:
            self.win_blocker.close()
