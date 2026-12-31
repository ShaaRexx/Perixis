"""Universal Gamepad adapter (Xbox XInput, Sony DualSense/DS4, Flydigi, 8BitDo, GameSir, Fantech).

Supports:
- Automatic detection of Sony DualSense (PS5), DualShock 4 (PS4), Flydigi, 8BitDo, GameSir, and XInput controllers
- Live Vibration / Rumble Motor Test (via XInputSetState / HID)
- Sony DualSense & DualShock 4 USB Lightbar RGB color control
- Live Battery % readout (XInput battery info / DualSense HID)
"""
from __future__ import annotations

import ctypes
import hashlib
import time
from typing import Any

import hid

from core.device_base import BaseDevice, DeviceInfo, device_operation, require_write

GAMEPAD_MODELS: dict[tuple[int, int], dict[str, str]] = {
    (0x054C, 0x0CE6): {"id": "sony-dualsense", "name": "Sony DualSense (PS5)", "brand": "Sony", "kind": "dualsense"},
    (0x054C, 0x0DF2): {"id": "sony-dualsense-edge", "name": "Sony DualSense Edge", "brand": "Sony", "kind": "dualsense"},
    (0x054C, 0x09CC): {"id": "sony-ds4", "name": "Sony DualShock 4 (PS4)", "brand": "Sony", "kind": "ds4"},
    (0x054C, 0x05C4): {"id": "sony-ds4-v1", "name": "Sony DualShock 4", "brand": "Sony", "kind": "ds4"},
    (0x045E, 0x0B12): {"id": "xbox-series", "name": "Xbox Wireless Controller", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x0B13): {"id": "xbox-series-bt", "name": "Xbox Wireless Controller (BT)", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x02EA): {"id": "xbox-one", "name": "Xbox One Controller", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x028E): {"id": "xbox-360", "name": "Xbox 360 / XInput Gamepad", "brand": "Microsoft", "kind": "xinput"},
    # --- Wraith Esports & Turkey-Popular Gamepads ---
    (0x413D, 0x2104): {"id": "bbw-rainbow2", "name": "BigBig Won Blitz 2 / Rainbow 2 Pro", "brand": "BigBig Won", "kind": "xinput"},
    (0x413D, 0x2106): {"id": "bbw-dongle", "name": "BigBig Won Wireless Gamepad", "brand": "BigBig Won", "kind": "xinput"},
    (0x4131, 0x3519): {"id": "bbw-gale", "name": "BigBig Won Gale Hall", "brand": "BigBig Won", "kind": "xinput"},
    (0xE2B7, 0x122C): {"id": "bbw-storm", "name": "BigBig Won Mojhon Storm", "brand": "BigBig Won", "kind": "xinput"},
    (0x20BC, 0x5001): {"id": "fantech-shooter3", "name": "Fantech Shooter III (WGP13S)", "brand": "Fantech", "kind": "xinput"},
    (0x0F0D, 0x0162): {"id": "fantech-eos", "name": "Fantech EOS Pro / Switch Pad", "brand": "Fantech", "kind": "xinput"},
    (0x057E, 0x2009): {"id": "switch-pro-gulikit", "name": "Nintendo Switch Pro / GuliKit Controller", "brand": "Nintendo / GuliKit", "kind": "xinput"},
    (0x0079, 0x181C): {"id": "easysmx-pusat", "name": "EasySMX / Monster Pusat Gamepad", "brand": "EasySMX / Pusat", "kind": "xinput"},
    (0x2F24, 0x0091): {"id": "pusat-clutch", "name": "Monster Pusat Clutch Gamepad", "brand": "Monster Pusat", "kind": "xinput"},
}

GAMEPAD_BRAND_VIDS: dict[int, tuple[str, str]] = {
    0x37D7: ("Flydigi", "flydigi"),
    0x2DC8: ("8BitDo", "8bitdo"),
    0x3537: ("GameSir", "gamesir"),
    0x413D: ("BigBig Won", "bigbigwon"),
    0x4131: ("BigBig Won", "bigbigwon"),
    0x20BC: ("Fantech", "fantech"),
    0x0079: ("EasySMX / Monster Pusat", "xinput"),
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


def _connected_slots():
    xi = _load_xinput()
    if not xi or not hasattr(xi, "XInputGetState"):
        return []
    return [slot for slot in range(4) if xi.XInputGetState(slot, ctypes.create_string_buffer(16)) == 0]


def _xinput_get_battery(slot: int) -> dict[str, Any]:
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


def _xinput_rumble_pulse(slot: int, left: int = 38000, right: int = 38000, duration_s: float = 0.45) -> bool:
    xi = _load_xinput()
    if xi is None or not hasattr(xi, "XInputSetState"):
        return False

    if slot not in _connected_slots():
        return False
    vib = XINPUT_VIBRATION(left, right)
    if xi.XInputSetState(slot, ctypes.byref(vib)) != 0:
        return False
    try:
        time.sleep(duration_s)
    finally:
        stopped = xi.XInputSetState(slot, ctypes.byref(XINPUT_VIBRATION()))
    return stopped == 0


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
        xinput_slot: int | None = None,
    ):
        self.device_id = device_id
        self.name = name
        self.brand = brand
        self.kind = kind
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.hid_path = hid_path
        self.xinput_slot = xinput_slot if xinput_slot in range(4) else None
        self.usb_output = bool(hid_path) and kind in ("dualsense", "ds4")
        self._last_lightbar = "#38bdf8"
        self._trigger_mode = "off"
        self._player_leds = 1

    @device_operation
    def set_lightbar(self, color_hex: str) -> dict[str, Any]:
        """Set RGB Lightbar color on Sony DualSense / DualShock 4 over USB HID."""
        hex_clean = (color_hex or "#38bdf8").lstrip("#")
        if len(hex_clean) != 6:
            hex_clean = "38bdf8"
        r, g, b = int(hex_clean[0:2], 16), int(hex_clean[2:4], 16), int(hex_clean[4:6], 16)

        if not self.supports("lightbar"):
            return {"ok": False, "error": "Lightbar sadece DualSense / DualShock 4 destekler"}

        dev = hid.device()
        try:
            dev.open_path(self.hid_path)
            if self.kind == "dualsense":
                # DualSense USB Output Report 0x02 (48 bytes): valid_flag1 bit 2 = lightbar
                pkt = [0] * 48
                pkt[0] = 0x02
                pkt[2] = 0x04  # Lightbar color flag
                pkt[45] = r
                pkt[46] = g
                pkt[47] = b
                require_write(dev.write(pkt), len(pkt))
            else:
                # DualShock 4 USB Output Report 0x05 (32 bytes)
                pkt = [0] * 32
                pkt[0] = 0x05
                pkt[1] = 0xFF
                pkt[6] = r
                pkt[7] = g
                pkt[8] = b
                require_write(dev.write(pkt), len(pkt))
            self._last_lightbar = f"#{hex_clean}"
            return {"ok": True, "color": self._last_lightbar}
        finally:
            dev.close()

    @device_operation
    def test_vibration(self, left_pct: int = 60, right_pct: int = 60) -> dict[str, Any]:
        """Pulse vibration motors at chosen left/right intensity (0–100%)."""
        l_val = max(0, min(65535, int((max(0, min(100, int(left_pct))) / 100.0) * 65535)))
        r_val = max(0, min(65535, int((max(0, min(100, int(right_pct))) / 100.0) * 65535)))
        if self.xinput_slot is not None and _xinput_rumble_pulse(self.xinput_slot, left=l_val, right=r_val):
            return {"ok": True}
        return {"ok": False, "error": "Titreşim motoru tetiklenemedi"}

    @device_operation
    def set_adaptive_triggers(self, mode: str) -> dict[str, Any]:
        """Set Sony DualSense adaptive trigger effect ('off' | 'resistance' | 'weapon')."""
        m = (mode or "off").lower()
        if not self.supports("triggers"):
            return {"ok": False, "error": "Adaptive Trigger yalnızca Sony DualSense destekler"}
        dev = hid.device()
        try:
            dev.open_path(self.hid_path)
            pkt = [0] * 48
            pkt[0] = 0x02
            pkt[1] = 0x0C  # valid_flag0: right (0x04) + left (0x08) trigger effects
            if m == "resistance":
                # Continuous resistance (mode 0x01, start=1, force=200)
                pkt[11], pkt[12], pkt[13] = 0x01, 0x01, 0xC8
                pkt[22], pkt[23], pkt[24] = 0x01, 0x01, 0xC8
            elif m == "weapon":
                # Section resistance / weapon click (mode 0x02, start=2, end=6, force=220)
                pkt[11], pkt[12], pkt[13], pkt[14] = 0x02, 0x02, 0x06, 0xDC
                pkt[22], pkt[23], pkt[24], pkt[25] = 0x02, 0x02, 0x06, 0xDC
            else:
                pkt[11] = 0x05  # Off
                pkt[22] = 0x05
            require_write(dev.write(pkt), len(pkt))
            self._trigger_mode = m
            return {"ok": True, "trigger_mode": m}
        finally:
            dev.close()

    @device_operation
    def set_player_leds(self, count: int) -> dict[str, Any]:
        """Set DualSense player indicator LEDs (0..4)."""
        cnt = max(0, min(4, int(count)))
        if not self.supports("player_leds"):
            return {"ok": False, "error": "Player LED yalnızca Sony DualSense destekler"}
        bit_map = {0: 0x00, 1: 0x04, 2: 0x0A, 3: 0x15, 4: 0x1B}
        dev = hid.device()
        try:
            dev.open_path(self.hid_path)
            pkt = [0] * 48
            pkt[0] = 0x02
            pkt[2] = 0x10  # valid_flag1: player LEDs
            pkt[44] = bit_map.get(cnt, 0x04)
            require_write(dev.write(pkt), len(pkt))
            self._player_leds = cnt
            return {"ok": True, "player_leds": cnt}
        finally:
            dev.close()

    def get_info(self) -> DeviceInfo:
        caps = ["battery", "vibration"] if self.xinput_slot is not None else []
        if self.usb_output:
            caps.append("lightbar")
            if self.kind == "dualsense":
                caps.extend(["triggers", "player_leds"])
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

    @device_operation
    def get_battery(self):
        if self.xinput_slot is None:
            return {"ok": False, "error": "UNSUPPORTED"}
        return _xinput_get_battery(self.xinput_slot)

    @device_operation
    def get_state(self) -> dict[str, Any]:
        return {
            "capabilities": self.get_info().capabilities,
            "id": self.device_id,
            "name": self.name,
            "brand": self.brand,
            "family": "gamepad",
            "kind": self.kind,
            "battery": self.get_battery(),
            "xinput_slot": self.xinput_slot,
            "lightbar": self._last_lightbar,
            "trigger_mode": self._trigger_mode,
            "player_leds": self._player_leds,
        }

    @classmethod
    def detect_all(cls, interfaces=None) -> list[UniversalGamepad]:
        found: list[UniversalGamepad] = []
        seen = set()
        for d in (hid.enumerate() if interfaces is None else interfaces):
            vid, pid = d["vendor_id"], d["product_id"]
            path = d.get("path")
            if not path or path in seen or d.get("usage_page", 1) != 1 or d.get("usage", 5) not in (4, 5):
                continue
            meta = GAMEPAD_MODELS.get((vid, pid))
            if not meta:
                if vid not in GAMEPAD_BRAND_VIDS:
                    continue
                brand, kind = GAMEPAD_BRAND_VIDS[vid]
                meta = {"id": f"{kind}-{pid:04x}", "name": d.get("product_string") or f"{brand} Gamepad",
                        "brand": brand, "kind": kind}
            seen.add(path)
            suffix = hashlib.sha256(path).hexdigest()[:12]
            pad = cls(f"{meta['id']}-{suffix}", meta["name"], meta["brand"], meta["kind"], vid, pid, path)
            if d.get("bus_type") == 2 or b"bth" in path.lower():
                pad.usb_output = False  # Sony Bluetooth needs a different report format.
            found.append(pad)

        # XInput exposes slots, not HID paths. Never infer a permutation for multiple pads.
        slots = _connected_slots()
        candidates = [pad for pad in found if pad.kind not in ("ds4", "dualsense")]
        if len(slots) == len(candidates) == 1:
            candidates[0].xinput_slot = slots[0]
        else:
            for slot in slots:
                found.append(cls(f"xinput-slot-{slot}", f"XInput #{slot + 1}", "XInput", "xinput", 0, slot,
                                 xinput_slot=slot))
        return found
