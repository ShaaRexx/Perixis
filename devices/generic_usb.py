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
from core.device_base import BaseDevice, DeviceInfo, device_operation
from devices.generic_keyboard import GLOBAL_WIN_BLOCKER, send_media_key
from devices.wraith_w1 import (
    _get_windows_mouse_settings,
    _set_windows_enhance_precision,
    _set_windows_pointer_speed,
)


def classify_hid_category(interfaces: list[dict[str, Any]]) -> str:
    """Accurately classify a USB HID device into mouse/keyboard/headset/gamepad/other."""
    has_mouse = any(d.get("usage_page") == 0x0001 and d.get("usage") == 0x0002 for d in interfaces)
    kbd_count = sum(1 for d in interfaces if d.get("usage_page") == 0x0001 and d.get("usage") == 0x0006)
    has_kbd = kbd_count > 0
    has_gamepad = any(d.get("usage_page") == 0x0001 and d.get("usage") in (0x0004, 0x0005) for d in interfaces)
    has_audio_ctrl = any(d.get("usage_page") in (0x000B, 0x000C) for d in interfaces)

    prod = next((d.get("product_string") or d.get("product") for d in interfaces if d.get("product_string") or d.get("product")), "") or ""
    mfr = next((d.get("manufacturer_string") or d.get("manufacturer") for d in interfaces if d.get("manufacturer_string") or d.get("manufacturer")), "") or ""
    combined = f"{mfr} {prod}".lower()

    # 1. Explicit hardware name cues take highest priority
    if has_gamepad or any(w in combined for w in ("gamepad", "controller", "dualsense", "dualshock", "xbox", "joystick")):
        return "gamepad"
    if any(w in combined for w in ("headset", "headphone", "earphone", "audio", "neptune", "atk n9", "n9 ultra", "n9 pro", "n9 v2", "mercury m1", "siren v1", "fuxi", "h2002", "7.1", "mic")):
        return "headset"
    if "mouse" in combined:
        return "mouse"
    if any(w in combined for w in ("keyboard", "keypad")):
        return "keyboard"

    # 2. HID usage topology rules
    # Two+ keyboard interfaces (Boot KB + NKRO KB, e.g. Compx 0x3554:0xFA09) is a keyboard even if it exposes macro mouse/media
    if kbd_count >= 2:
        return "keyboard"
    if has_mouse and not has_kbd:
        return "mouse"
    if has_kbd and not has_mouse:
        return "keyboard"
    if has_mouse and has_kbd:
        # Gaming mice commonly expose a secondary keyboard interface for macros + 0x000C for media keys
        return "mouse"
    if has_audio_ctrl:
        return "headset"
    return "other"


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

    if has_hidpp and vendor_id == 0x046D:
        proto = "logitech_hidpp"
        proto_label = "Logitech HID++ 2.0 (Pil / RGB / Özellik Keşfi destekli)"
    elif has_vendor:
        proto = "vendor_hid"
        proto_label = "Özel Vendor HID (Genel kontroller + HID geliştirici raporu)"
    else:
        proto = "standard_hid"
        proto_label = "Standart USB HID (Genel sistem kontrolleri)"

    cat_guess = classify_hid_category(interfaces)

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
        self.audio = (
            AudioManager(
                name.removeprefix("Logitech ").removesuffix(" Wireless"),
                vendor_id=vendor_id,
                product_id=product_id,
            )
            if category == "headset"
            else None
        )
        self.win_blocker = GLOBAL_WIN_BLOCKER if category == "keyboard" else None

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

    @device_operation
    def get_state(self) -> dict[str, Any]:
        base: dict[str, Any] = {
            "capabilities": self.get_info().capabilities,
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

    @device_operation
    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        if not self.supports("pointer_speed"):
            return {"ok": False, "error": "UNSUPPORTED"}
        return {"ok": True, "pointer_speed": _set_windows_pointer_speed(speed)}

    @device_operation
    def set_enhance_precision(self, enabled: bool) -> dict[str, Any]:
        if not self.supports("enhance_precision"):
            return {"ok": False, "error": "UNSUPPORTED"}
        return {"ok": True, "enhance_precision": _set_windows_enhance_precision(enabled)}

    @device_operation
    def set_win_key_lock(self, enabled: bool) -> dict[str, Any]:
        if not self.win_blocker:
            return {"ok": False}
        actual = self.win_blocker.set_enabled(enabled)
        return {"ok": actual == bool(enabled), "win_key_lock": actual}

    @device_operation
    def trigger_media(self, action: str) -> dict[str, Any]:
        if not self.supports("media_keys"):
            return {"ok": False, "error": "UNSUPPORTED"}
        return {"ok": send_media_key(action), "action": action}
