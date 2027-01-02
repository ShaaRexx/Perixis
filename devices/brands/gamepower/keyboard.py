"""Gamepower / Sino Wealth keyboard adapter with software Game Mode (Win-key lock) & media controls."""
from __future__ import annotations

from typing import Any

import hid

from core import support
from core.device_base import BaseDevice, DeviceInfo, device_operation

from devices.generic.keyboard import GLOBAL_WIN_BLOCKER, send_media_key

SINO_WEALTH_VID = 0x258A
GAMEPOWER_PID = 0x002A


class GamepowerKeyboard(BaseDevice):
    """Detects Gamepower (Sino Wealth) keyboard and provides software Game Mode & media keys."""

    def __init__(self, product_name: str = "Gamepower Keyboard", vendor_interfaces: int = 0):
        self.product_name = (product_name or "Gamepower Keyboard").strip()
        self.vendor_interfaces = vendor_interfaces
        self.win_blocker = GLOBAL_WIN_BLOCKER

    @device_operation
    def set_win_key_lock(self, enabled: bool) -> dict[str, Any]:
        actual = self.win_blocker.set_enabled(enabled)
        return {"ok": actual == bool(enabled), "win_key_lock": actual}

    @device_operation
    def trigger_media(self, action: str) -> dict[str, Any]:
        ok = send_media_key(action)
        return {"ok": ok, "action": action}

    def get_info(self) -> DeviceInfo:
        return DeviceInfo(
            id="gamepower-kb",
            name="Gamepower Klavye",
            brand="Gamepower (Sino Wealth)",
            category="keyboard",
            vendor_id=SINO_WEALTH_VID,
            product_id=GAMEPOWER_PID,
            connected=True,
            capabilities=list(support.WINDOWS["keyboard"]),
            extra={
                "usb_product": self.product_name,
                "note": "Driver'sız model — donanımsal RGB klavyeden, Oyun Modu & Medya kısayolları GearHub'dan yönetilir.",
            },
        )

    @device_operation
    def get_state(self) -> dict[str, Any]:
        return {
            "capabilities": self.get_info().capabilities,
            "id": "gamepower-kb",
            "connected": True,
            "usb_product": self.product_name,
            "vendor_interfaces": self.vendor_interfaces,
            "win_key_lock": self.win_blocker.enabled,
        }

    @classmethod
    def detect(cls, interfaces=None) -> GamepowerKeyboard | None:
        matches = [
            d for d in (hid.enumerate(SINO_WEALTH_VID) if interfaces is None else interfaces)
            if d["vendor_id"] == SINO_WEALTH_VID and d["product_id"] == GAMEPOWER_PID
        ]
        if not matches:
            return None
        vendor_count = sum(1 for d in matches if d["usage_page"] >= 0xFF00)
        name = matches[0].get("product_string") or "Gaming KB"
        return cls(product_name=name, vendor_interfaces=vendor_count)
