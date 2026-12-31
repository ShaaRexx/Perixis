"""Compx / WebHID Esports Mouse family adapter.

Supports popular Compx/Nordic WebHID esports mice:
- VXE R1 / R1 Pro / Mad R, Attack Shark X3 / R1, Darmoshark M3, Lamzu Atlantis / Maya, Wraith W1 SE
- Live Battery % & Charging (Compx 17-byte Report ID 0x08, cmd 0x04)
- Polling Rate (125 / 250 / 500 / 1000 / 2000 / 4000 Hz)
- Windows Pointer Speed & Enhance Pointer Precision
"""
from __future__ import annotations

import threading
import time
from typing import Any

import hid

from core.device_base import BaseDevice, DeviceInfo
from devices.wraith_w1 import (
    _get_windows_mouse_settings,
    _set_windows_enhance_precision,
    _set_windows_pointer_speed,
)

COMPX_MICE: dict[tuple[int, int], dict[str, str]] = {
    # --- VXE / VGN ---
    (0x373B, 0x1055): {"id": "vxe-r1-pro", "name": "VXE R1 Pro", "brand": "VXE / VGN"},
    (0x373B, 0x1058): {"id": "vxe-mad-r", "name": "VXE Mad R", "brand": "VXE / VGN"},
    (0x373B, 0x104D): {"id": "vxe-mad-r-w", "name": "VXE Mad R (8K Wireless)", "brand": "VXE / VGN"},
    (0x373B, 0x1040): {"id": "vxe-mad-r-major", "name": "VXE Mad R Major+", "brand": "VXE / VGN"},
    (0x373B, 0x103F): {"id": "vxe-mad-r-wired", "name": "VXE Mad R (Wired)", "brand": "VXE / VGN"},
    (0x373B, 0x104C): {"id": "vxe-mad-r-major-wired", "name": "VXE Mad R Major+ (Wired)", "brand": "VXE / VGN"},
    (0x3554, 0xF58E): {"id": "vxe-r1-se", "name": "VXE R1 / Compx Mouse", "brand": "VXE / Compx"},
    # --- ATK (Wraith Esports) ---
    (0x373B, 0x1278): {"id": "atk-f1-8k", "name": "ATK F1 Pro / Ultimate (8K)", "brand": "ATK"},
    (0x373B, 0x1031): {"id": "atk-f1-ult", "name": "ATK F1 Ultimate", "brand": "ATK"},
    (0x373B, 0x102E): {"id": "atk-f1-pro", "name": "ATK F1 Pro", "brand": "ATK"},
    # --- Scyrox (Wraith Esports) ---
    (0x3554, 0xF5F7): {"id": "scyrox-v8", "name": "Scyrox V8 (8K Wireless)", "brand": "Scyrox"},
    (0x3554, 0xF5F6): {"id": "scyrox-v8-wired", "name": "Scyrox V8 (Wired)", "brand": "Scyrox"},
    # --- Ninjutso (Wraith Esports) ---
    (0x1915, 0xAE11): {"id": "ninjutso-sora-v2", "name": "Ninjutso Sora V2", "brand": "Ninjutso"},
    (0x1915, 0xAE16): {"id": "ninjutso-sora-v2-b", "name": "Ninjutso Sora V2", "brand": "Ninjutso"},
    (0x1915, 0xAE1C): {"id": "ninjutso-sora-v2-c", "name": "Ninjutso Sora V2 (8K)", "brand": "Ninjutso"},
    # --- Attack Shark / Darmoshark / Lamzu / Wraith W1 SE ---
    (0x3554, 0xF58F): {"id": "attack-shark-x3", "name": "Attack Shark X3", "brand": "Attack Shark"},
    (0x1D57, 0xFA60): {"id": "attack-shark-x3-b", "name": "Attack Shark X3", "brand": "Attack Shark"},
    (0x260D, 0x1019): {"id": "darmoshark-m3", "name": "Darmoshark M3", "brand": "Darmoshark"},
    (0x3554, 0xF50F): {"id": "lamzu-atlantis", "name": "Lamzu Atlantis / Maya", "brand": "Lamzu"},
    (0x0738, 0xA09F): {"id": "wraith-w1-se-wired", "name": "Wraith W1 SE", "brand": "Wraith"},
    (0x0738, 0xA0AF): {"id": "wraith-w1-se", "name": "Wraith W1 SE Wireless", "brand": "Wraith"},
}

COMPX_POLL_MAP = {125: 8, 250: 4, 500: 2, 1000: 1, 2000: 0x10, 4000: 0x20}


def _compx_checksum(buf17: list[int]) -> list[int]:
    """Compx 17-byte packet checksum: byte 16 = (0x55 - sum(bytes 0..15)) & 0xFF."""
    out = (list(buf17) + [0] * 17)[:17]
    total = sum(out[0:16]) & 0xFF
    out[16] = (0x55 - total) & 0xFF
    return out


class CompxMouse(BaseDevice):
    """HID controller for Compx / WebHID esports mice."""

    def __init__(self, hid_path: bytes, vendor_id: int, product_id: int, meta: dict[str, str]):
        self.hid_path = hid_path
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.meta = meta
        self._lock = threading.Lock()
        self._dev: hid.device | None = None
        self._last_polling = 1000

    def _ensure_open(self) -> hid.device:
        if self._dev is None:
            dev = hid.device()
            dev.open_path(self.hid_path)
            dev.set_nonblocking(False)
            self._dev = dev
        return self._dev

    def close(self) -> None:
        with self._lock:
            if self._dev is not None:
                try:
                    self._dev.close()
                except Exception:
                    pass
                self._dev = None

    def _compx_xfer(self, cmd: int, payload: list[int] | None = None) -> list[int] | None:
        payload = payload or []
        pkt = [0x08, cmd & 0xFF, 0x00, 0x00, 0x00, len(payload) & 0xFF] + payload
        pkt = _compx_checksum(pkt)
        with self._lock:
            try:
                dev = self._ensure_open()
                dev.send_feature_report(pkt)
                time.sleep(0.03)
                resp = dev.get_feature_report(0x08, 17)
                return list(resp) if resp else None
            except Exception:
                self._dev = None
                return None

    def get_battery(self) -> dict[str, Any]:
        # Compx battery query: cmd 0x04 -> resp[6] = battery %, resp[7] = charging
        resp = self._compx_xfer(0x04)
        if resp and len(resp) >= 8 and resp[1] == 0x04:
            pct = min(100, resp[6])
            charging = resp[7] == 1
            if pct > 0 or charging:
                return {"available": True, "percent": pct, "charging": charging}
        return {"available": False, "percent": None, "charging": False}

    def set_polling_rate(self, hz: int) -> dict[str, Any]:
        hz = int(hz)
        code = COMPX_POLL_MAP.get(hz)
        if code is None:
            return {"ok": False, "error": f"Geçersiz polling rate: {hz}"}
        # Compx write register 0x0000 = polling rate
        self._compx_xfer(0x07, [0x00, 0x00, code, (0x55 - code) & 0xFF])
        self._last_polling = hz
        return {"ok": True, "polling_hz": hz}

    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        return {"ok": True, "pointer_speed": _set_windows_pointer_speed(speed)}

    def set_enhance_precision(self, enabled: bool) -> dict[str, Any]:
        return {"ok": True, "enhance_precision": _set_windows_enhance_precision(enabled)}

    def get_info(self) -> DeviceInfo:
        return DeviceInfo(
            id=self.meta["id"],
            name=self.meta["name"],
            brand=self.meta["brand"],
            category="mouse",
            vendor_id=self.vendor_id,
            product_id=self.product_id,
            connected=True,
            capabilities=["battery", "polling_rate", "pointer_speed"],
            extra={"family": "compx_mouse"},
        )

    def get_state(self) -> dict[str, Any]:
        win_cfg = _get_windows_mouse_settings()
        return {
            "id": self.meta["id"],
            "name": self.meta["name"],
            "brand": self.meta["brand"],
            "family": "compx_mouse",
            "battery": self.get_battery(),
            "polling_hz": self._last_polling,
            "pointer_speed": win_cfg["pointer_speed"],
            "enhance_precision": win_cfg["enhance_precision"],
        }

    @classmethod
    def detect_all(cls) -> list[CompxMouse]:
        found: list[CompxMouse] = []
        seen: set[tuple[int, int]] = set()
        all_hid = hid.enumerate()

        # Group interfaces per (vid, pid) to know which devices are mice and find their vendor HID path
        by_pair: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for d in all_hid:
            by_pair.setdefault((d["vendor_id"], d["product_id"]), []).append(d)

        # Wildcard esports mouse VIDs (ATK / VXE / VGN / Compx / Scyrox / Lamzu / Waizowl / Zaopin / Attack Shark)
        WILDCARD_MOUSE_VIDS = {
            0x373B: "ATK / VXE",
            0x3554: "Compx / Wraith",
        }

        for key, ifaces in by_pair.items():
            if key in seen:
                continue
            vid, pid = key
            vendor_iface = next((x for x in ifaces if x["usage_page"] >= 0xFF00), None)
            if vendor_iface is None:
                continue

            if key in COMPX_MICE:
                seen.add(key)
                found.append(cls(vendor_iface["path"], vid, pid, COMPX_MICE[key]))
                continue

            # Wildcard match for any new ATK / VXE / Scyrox / Lamzu / Compx mouse PID
            if vid in WILDCARD_MOUSE_VIDS:
                has_mouse_usage = any(x["usage_page"] == 0x0001 and x["usage"] == 0x0002 for x in ifaces)
                if has_mouse_usage:
                    raw_name = next((x.get("product_string") for x in ifaces if x.get("product_string")), "") or ""
                    raw_mfr = next((x.get("manufacturer_string") for x in ifaces if x.get("manufacturer_string")), "") or ""
                    clean_name = raw_name.strip() or f"{WILDCARD_MOUSE_VIDS[vid]} Mouse ({pid:04X})"
                    brand = raw_mfr.strip() or WILDCARD_MOUSE_VIDS[vid]
                    if "atk" in clean_name.lower():
                        brand = "ATK"
                    elif "vxe" in clean_name.lower() or "vgn" in clean_name.lower():
                        brand = "VXE / VGN"
                    elif "scyrox" in clean_name.lower():
                        brand = "Scyrox"
                    elif "lamzu" in clean_name.lower():
                        brand = "Lamzu"
                    elif "wraith" in clean_name.lower():
                        brand = "Wraith"
                    meta = {
                        "id": f"esports-{vid:04x}-{pid:04x}",
                        "name": clean_name,
                        "brand": brand,
                    }
                    seen.add(key)
                    found.append(cls(vendor_iface["path"], vid, pid, meta))
        return found
