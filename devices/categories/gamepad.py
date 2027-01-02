"""Universal Gamepad adapter (Xbox XInput, Sony DualSense/DS4, Flydigi, 8BitDo, GameSir, Fantech).

Supports:
- Automatic detection of Sony DualSense (PS5), DualShock 4 (PS4), Flydigi, 8BitDo, GameSir, and XInput controllers
- Live Vibration / Rumble Motor Test (via XInputSetState / HID)
- Sony DualSense & DualShock 4 USB Lightbar RGB color control
- Live Battery % readout (XInput battery info / DualSense HID)
"""
from __future__ import annotations

import hashlib
from typing import Any

import hid

from core import support
from core.device_base import BaseDevice, DeviceInfo, cached_battery, device_operation
from devices.brands.sony.gamepad import SonyGamepadControls
from devices.protocols import xinput

GAMEPAD_MODELS: dict[tuple[int, int], dict[str, str]] = {
    (0x054C, 0x0CE6): {"id": "sony-dualsense", "name": "Sony DualSense (PS5)", "brand": "Sony", "kind": "dualsense"},
    (0x054C, 0x0DF2): {"id": "sony-dualsense-edge", "name": "Sony DualSense Edge", "brand": "Sony", "kind": "dualsense"},
    (0x054C, 0x09CC): {"id": "sony-ds4", "name": "Sony DualShock 4 (PS4)", "brand": "Sony", "kind": "ds4"},
    (0x054C, 0x05C4): {"id": "sony-ds4-v1", "name": "Sony DualShock 4", "brand": "Sony", "kind": "ds4"},
    (0x045E, 0x0B12): {"id": "xbox-series", "name": "Xbox Wireless Controller", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x0B13): {"id": "xbox-series-bt", "name": "Xbox Wireless Controller (BT)", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x02EA): {"id": "xbox-one", "name": "Xbox One Controller", "brand": "Microsoft", "kind": "xinput"},
    (0x045E, 0x028E): {"id": "xbox-360", "name": "Xbox 360 / XInput Gamepad", "brand": "Microsoft", "kind": "xinput"},
    # USB identities from Linux xpad. Only a connected XInput slot enables controls.
    (0x10F5, 0x7005): {"id": "tb-recon", "name": "Turtle Beach Recon Controller", "brand": "Turtle Beach", "kind": "xinput"},
    (0x10F5, 0x7008): {"id": "tb-recon", "name": "Turtle Beach Recon Controller", "brand": "Turtle Beach", "kind": "xinput"},
    (0x10F5, 0x7073): {"id": "tb-stealth-ultra", "name": "Turtle Beach Stealth Ultra", "brand": "Turtle Beach", "kind": "xinput"},
    (0x3285, 0x0603): {"id": "nacon-pro-compact", "name": "Nacon Pro Compact", "brand": "Nacon", "kind": "xinput"},
    (0x11C9, 0x55F0): {"id": "nacon-gc100xf", "name": "Nacon GC-100XF", "brand": "Nacon", "kind": "xinput"},
    (0x3285, 0x0607): {"id": "nacon-gc100", "name": "Nacon GC-100", "brand": "Nacon", "kind": "xinput"},
    (0x20D6, 0x2009): {"id": "powera-enhanced", "name": "PowerA Enhanced Wired for Xbox Series X|S", "brand": "PowerA", "kind": "xinput"},
    (0x20D6, 0x400B): {"id": "powera-fusion4", "name": "PowerA FUSION Pro 4 Wired", "brand": "PowerA", "kind": "xinput"},
    (0x20D6, 0x890B): {"id": "powera-moga", "name": "PowerA MOGA XP-Ultra", "brand": "PowerA", "kind": "xinput"},
    (0x0E6F, 0x024C): {"id": "pdp-victrix-bfg", "name": "PDP Victrix Pro BFG Wired for Xbox", "brand": "PDP", "kind": "xinput"},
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
class UniversalGamepad(SonyGamepadControls, BaseDevice):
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
        self.wireless_receiver = False
        self.xinput_slot = xinput_slot if xinput_slot in range(4) else None
        self.usb_output = bool(hid_path) and kind in ("dualsense", "ds4")
        self._last_lightbar = "#38bdf8"
        self._trigger_mode = "off"
        self._player_leds = 1

    @device_operation
    def test_vibration(self, left_pct: int = 60, right_pct: int = 60) -> dict[str, Any]:
        """Pulse vibration motors at chosen left/right intensity (0–100%)."""
        l_val = max(0, min(65535, int((max(0, min(100, int(left_pct))) / 100.0) * 65535)))
        r_val = max(0, min(65535, int((max(0, min(100, int(right_pct))) / 100.0) * 65535)))
        if self.xinput_slot is not None and xinput.rumble_pulse(self.xinput_slot, left=l_val, right=r_val):
            return {"ok": True}
        return {"ok": False, "error": "Titreşim motoru tetiklenemedi"}

    def get_info(self) -> DeviceInfo:
        caps = support.gamepad_features(self.kind, self.usb_output, self.xinput_slot is not None)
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
    @cached_battery
    def get_battery(self):
        if self.xinput_slot is None:
            return {"ok": False, "error": "UNSUPPORTED"}
        battery = xinput.get_battery(self.xinput_slot)
        if self.wireless_receiver:
            # XInput describes the USB receiver and exposes no cell percentage.
            battery.update(wired=False, wireless_receiver=True)
        return battery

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
        interfaces = hid.enumerate() if interfaces is None else list(interfaces)
        # 310A is also used by a wired edition. The XInput collection may use
        # the wireless name on both. Require matching physical HID descriptors.
        editions = {str(row.get("product_string") or "").lower() for row in interfaces
                    if (row["vendor_id"], row["product_id"]) == (0x2DC8, 0x310A)
                    and row.get("usage") not in (4, 5) and row.get("product_string")}
        for d in interfaces:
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
            if ((vid, pid) == (0x2DC8, 0x310A) and d.get("bus_type") != 2
                    and editions == {"8bitdo ultimate 2c wireless controller"}):
                pad.wireless_receiver = True
            found.append(pad)

        # XInput exposes slots, not HID paths. Never infer a permutation for multiple pads.
        slots = xinput.connected_slots()
        candidates = [pad for pad in found if pad.kind not in ("ds4", "dualsense")]
        if len(slots) == len(candidates) == 1:
            candidates[0].xinput_slot = slots[0]
        else:
            for slot in slots:
                found.append(cls(f"xinput-slot-{slot}", f"XInput #{slot + 1}", "XInput", "xinput", 0, slot,
                                 xinput_slot=slot))
        return found
