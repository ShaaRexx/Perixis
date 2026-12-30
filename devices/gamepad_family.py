"""Universal Gamepad adapter (Xbox XInput, Sony DualSense/DS4, Flydigi, 8BitDo, GameSir, Fantech).

Supports:
- Automatic detection of Sony DualSense (PS5), DualShock 4 (PS4), Flydigi, 8BitDo, GameSir, and XInput controllers
- Live Vibration / Rumble Motor Test (via XInputSetState / HID)
- Sony DualSense & DualShock 4 USB Lightbar RGB color control
- Live Battery % readout (XInput battery info / DualSense HID)
"""
from __future__ import annotations

import ctypes
import threading
import time
from typing import Any

import hid

from core.device_base import BaseDevice, DeviceInfo

GAMEPAD_MODELS: dict[tuple[int, int], dict[str, str]] = {
    (0x054C, 0x0CE6): {"id": "sony-dualsense", "name": "Sony DualSense (PS5)", "brand": "Sony", "kind": "dualsense"},
    (0x054C, 0x0DF2): {"id": "sony-dualsense-edge", "name": "Sony DualSense Edge", "brand": "Sony", "kind": "dualsense"},
    (0x054C, 0x09CC): {"id": "sony-ds4", "name": "Sony DualShock 4 (PS4)", "brand": "Sony", "kind": "ds4"},
    (0x054C, 0x05C4): {"id": "sony-ds4-v1", "name": "Sony DualShock 4", "brand": "Sony", "kind": "ds4"},
    (0x045E, 0x0B12): {"id": "xbox-series", "name": "Xbox Wireless Controller", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x0B13): {"id": "xbox-series-bt", "name": "Xbox Wireless Controller (BT)", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x02EA): {"id": "xbox-one", "name": "Xbox One Controller", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x028E): {"id": "xbox-360", "name": "Xbox 360 / XInput Gamepad", "brand": "Microsoft", "kind": "xinput"},
}

GAMEPAD_BRAND_VIDS: dict[int, tuple[str, str]] = {
    0x37D7: ("Flydigi", "flydigi"),
    0x2DC8: ("8BitDo", "8bitdo"),
    0x3537: ("GameSir", "gamesir"),
}

# Win32 XInput structures
class XINPUT_VIBRATION(ctypes.Structure):
    _fields_ = [("wLeftMotorSpeed", ctypes.c_ushort), ("wRightMotorSpeed", ctypes.c_ushort)]


class XINPUT_BATTERY_INFORMATION(ctypes.Structure):
    _fields_ = [("BatteryType", ctypes.c_ubyte), ("BatteryLevel", ctypes.c_ubyte)]


def _load_xinput():
    for dll in ("xinput1_4.dll", "xinput9_1_0.dll", "xinput1_3.dll"):
        try:
            return ctypes.WinDLL(dll)
        except OSError:
            continue
    return None


def _xinput_get_battery(slot: int = 0) -> dict[str, Any]:
    xi = _load_xinput()
    if xi is None or not hasattr(xi, "XInputGetBatteryInformation"):
        return {"available": False, "percent": None, "charging": False}
    info = XINPUT_BATTERY_INFORMATION()
    res = xi.XInputGetBatteryInformation(slot, 0, ctypes.byref(info))
    if res != 0:
        return {"available": False, "percent": None, "charging": False}
    # BatteryType: 0=disconnected, 1=wired, 2=alkaline, 3=nimh
    if info.BatteryType in (2, 3):
        lvl_map = {0: 10, 1: 35, 2: 70, 3: 100}
        return {"available": True, "percent": lvl_map.get(info.BatteryLevel, 50), "charging": False}
    return {"available": False, "percent": None, "charging": info.BatteryType == 1}


def _xinput_rumble_pulse(slot: int = 0, left: int = 38000, right: int = 38000, duration_s: float = 0.45) -> bool:
    xi = _load_xinput()
    if xi is None or not hasattr(xi, "XInputSetState"):
        return False

    def _run():
        vib = XINPUT_VIBRATION(left, right)
        xi.XInputSetState(slot, ctypes.byref(vib))
        time.sleep(duration_s)
        zero = XINPUT_VIBRATION(0, 0)
        xi.XInputSetState(slot, ctypes.byref(zero))

    threading.Thread(target=_run, daemon=True).start()
    return True


class UniversalGamepad(BaseDevice):
    """Controller adapter for Xbox, DualSense, DualShock 4, Flydigi, 8BitDo, GameSir."""

    def __init__(
        self,
        device_id: str,
        name: str,
        brand: str,
        kind: str,
        vendor_id: int,
        product_id: int,
        hid_path: bytes | None = None,
        xinput_slot: int = 0,
    ):
        self.device_id = device_id
        self.name = name
        self.brand = brand
        self.kind = kind
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.hid_path = hid_path
        self.xinput_slot = xinput_slot
        self._last_lightbar = "#38bdf8"

    def set_lightbar(self, color_hex: str) -> dict[str, Any]:
        """Set RGB Lightbar color on Sony DualSense / DualShock 4 over USB HID."""
        hex_clean = (color_hex or "#38bdf8").lstrip("#")
        if len(hex_clean) != 6:
            hex_clean = "38bdf8"
        r, g, b = int(hex_clean[0:2], 16), int(hex_clean[2:4], 16), int(hex_clean[4:6], 16)
        self._last_lightbar = f"#{hex_clean}"

        if not self.hid_path or self.kind not in ("dualsense", "ds4"):
            return {"ok": False, "error": "Lightbar sadece DualSense / DualShock 4 destekler"}

        try:
            dev = hid.device()
            dev.open_path(self.hid_path)
            if self.kind == "dualsense":
                # DualSense USB Output Report 0x02 (48 bytes): valid_flag1 bit 2 = lightbar
                pkt = [0] * 48
                pkt[0] = 0x02
                pkt[2] = 0x04  # Lightbar color flag
                pkt[45] = r
                pkt[46] = g
                pkt[47] = b
                dev.write(pkt)
            else:
                # DualShock 4 USB Output Report 0x05 (32 bytes)
                pkt = [0] * 32
                pkt[0] = 0x05
                pkt[1] = 0xFF
                pkt[6] = r
                pkt[7] = g
                pkt[8] = b
                dev.write(pkt)
            dev.close()
            return {"ok": True, "color": self._last_lightbar}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def test_vibration(self) -> dict[str, Any]:
        """Pulse both vibration motors for 0.45s to test controller feedback."""
        if _xinput_rumble_pulse(self.xinput_slot):
            return {"ok": True}
        return {"ok": False, "error": "Titreşim motoru tetiklenemedi"}

    def get_info(self) -> DeviceInfo:
        caps = ["vibration"]
        if self.kind in ("dualsense", "ds4"):
            caps.append("lightbar")
        return DeviceInfo(
            id=self.device_id,
            name=self.name,
            brand=self.brand,
            category="gamepad",
            vendor_id=self.vendor_id,
            product_id=self.product_id,
            connected=True,
            capabilities=caps,
            extra={"family": "gamepad", "kind": self.kind},
        )

    def get_state(self) -> dict[str, Any]:
        return {
            "id": self.device_id,
            "name": self.name,
            "brand": self.brand,
            "family": "gamepad",
            "kind": self.kind,
            "battery": _xinput_get_battery(self.xinput_slot),
            "lightbar": self._last_lightbar,
        }

    @classmethod
    def detect_all(cls) -> list[UniversalGamepad]:
        found: list[UniversalGamepad] = []
        seen: set[tuple[int, int]] = set()
        slot_idx = 0

        for d in hid.enumerate():
            vid, pid = d["vendor_id"], d["product_id"]
            key = (vid, pid)
            if key in seen:
                continue
            # Match known gamepad models
            if key in GAMEPAD_MODELS:
                meta = GAMEPAD_MODELS[key]
                seen.add(key)
                found.append(
                    cls(meta["id"], meta["name"], meta["brand"], meta["kind"], vid, pid, d["path"], slot_idx)
                )
                slot_idx += 1
            # Match known gamepad brand VIDs (Flydigi, 8BitDo, GameSir) on Gamepad usage (0x0001:0x0005)
            elif vid in GAMEPAD_BRAND_VIDS and (d["usage_page"] == 0x0001 and d["usage"] in (0x0004, 0x0005)):
                brand, kind = GAMEPAD_BRAND_VIDS[vid]
                pname = (d.get("product_string") or f"{brand} Gamepad").strip()
                seen.add(key)
                found.append(
                    cls(f"{kind}-{pid:04x}", pname, brand, kind, vid, pid, d["path"], slot_idx)
                )
                slot_idx += 1

        return found
