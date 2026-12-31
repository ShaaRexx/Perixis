"""Compx / ATK / VXE / WebHID Esports Mouse family adapter (V1 17-byte + V2 64-byte).

Supports popular esports mice:
- ATK F1 / X1 / Z1 / U2 / A9, VXE R1 / Mad R, VGN Dragonfly, Scyrox V8/V6,
  Ninjutso Sora V2, Attack Shark X3/R1, Darmoshark M3, Lamzu Atlantis/Maya, Wraith W1 SE
- Live Battery % & Charging (Report ID 0x08, cmd 0x04 via Output/Input + Feature fallback)
- Live Hardware DPI read/write (Compx/ATK EEPROM 0x0004 active stage & 0x000C stage table)
- Polling Rate (125 / 250 / 500 / 1000 / 2000 / 4000 / 8000 Hz)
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
    (0x373B, 0x11D9): {"id": "atk-8k-wireless", "name": "ATK 8K Wireless Mouse", "brand": "ATK"},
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

COMPX_POLL_MAP = {125: 0x08, 250: 0x04, 500: 0x02, 1000: 0x01, 2000: 0x10, 4000: 0x20, 8000: 0x40}


def _compx_checksum(buf: list[int], size: int = 17) -> list[int]:
    """Compx/ATK packet checksum: last byte = (0x55 - sum(bytes[0..size-2])) & 0xFF."""
    out = (list(buf) + [0] * size)[:size]
    total = sum(out[0 : size - 1]) & 0xFF
    out[size - 1] = (0x55 - total) & 0xFF
    return out


class CompxMouse(BaseDevice):
    """HID controller for Compx / ATK / VXE / WebHID esports mice (V1 17B & V2 64B)."""

    def __init__(
        self,
        hid_path: bytes,
        vendor_id: int,
        product_id: int,
        meta: dict[str, str],
        pkt_size: int = 17,
    ):
        self.hid_path = hid_path
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.meta = meta
        self.pkt_size = pkt_size
        self._lock = threading.Lock()
        self._dev: hid.device | None = None
        self._last_polling = 1000
        self._last_dpi = 800
        self._active_stage = 0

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

    def _compx_xfer(self, cmd: int, addr: int = 0, payload: list[int] | None = None, read_len: int | None = None) -> list[int] | None:
        payload = payload or []
        data_len = read_len if read_len is not None else len(payload)
        pkt = [0x08, cmd & 0xFF, 0x00, (addr >> 8) & 0xFF, addr & 0xFF, data_len & 0xFF] + payload
        pkt = _compx_checksum(pkt, self.pkt_size)

        with self._lock:
            try:
                dev = self._ensure_open()
                # Method 1: Output Report (write) + Input Report (read) — standard for ATK/VXE/Compx on Windows
                try:
                    written = dev.write(pkt)
                    if written > 0:
                        resp = dev.read(self.pkt_size, timeout_ms=140)
                        if resp and len(resp) >= 8:
                            return list(resp)
                except Exception:
                    pass

                # Method 2: Feature Report fallback (older Compx CX52850 firmware)
                try:
                    dev.send_feature_report(pkt)
                    time.sleep(0.03)
                    resp = dev.get_feature_report(0x08, self.pkt_size)
                    if resp and len(resp) >= 8:
                        return list(resp)
                except Exception:
                    pass
            except Exception:
                self._dev = None
        return None

    def get_battery(self) -> dict[str, Any]:
        # Compx / ATK V1 & V2 battery query: cmd 0x04 -> resp[6] = battery %, resp[7] = charging
        resp = self._compx_xfer(0x04)
        if resp and len(resp) >= 8 and resp[1] == 0x04:
            pct = min(100, resp[6])
            charging = resp[7] == 1
            if pct > 0 or charging:
                return {"available": True, "percent": pct, "charging": charging}
        return {"available": False, "percent": None, "charging": False}

    def read_dpi(self) -> int:
        """Read active DPI stage and DPI value from Compx/ATK EEPROM (0x0004 & 0x000C)."""
        try:
            st = self._compx_xfer(0x08, addr=0x0004, read_len=2)
            if st and len(st) >= 8 and st[1] == 0x08:
                self._active_stage = max(0, min(5, st[6]))
            dpi_addr = 0x000C + self._active_stage * 4
            dr = self._compx_xfer(0x08, addr=dpi_addr, read_len=4)
            if dr and len(dr) >= 10 and dr[1] == 0x08:
                x_lo = dr[6]
                hi = (dr[8] >> 2) & 0x03
                val = ((hi << 8) | x_lo)
                dpi = (val + 1) * 50
                if 50 <= dpi <= 30000:
                    self._last_dpi = dpi
        except Exception:
            pass
        return self._last_dpi

    def set_dpi(self, dpi: int) -> dict[str, Any]:
        """Set active DPI stage value in Compx/ATK EEPROM (50–26000 DPI in 50 DPI steps)."""
        clamped = max(50, min(26000, round(int(dpi) / 50) * 50))
        code = max(0, (clamped // 50) - 1)
        lo = code & 0xFF
        hi_bits = (code >> 8) & 0x03
        hi_byte = (hi_bits << 2) | (hi_bits << 6)
        chk = (0x55 - ((lo + lo + hi_byte) & 0xFF)) & 0xFF
        dpi_addr = 0x000C + self._active_stage * 4
        self._compx_xfer(0x07, addr=dpi_addr, payload=[lo, lo, hi_byte, chk])
        self._last_dpi = clamped
        return {"ok": True, "dpi": clamped}

    def set_polling_rate(self, hz: int) -> dict[str, Any]:
        hz = int(hz)
        code = COMPX_POLL_MAP.get(hz)
        if code is None:
            return {"ok": False, "error": f"Geçersiz polling rate: {hz}"}
        self._compx_xfer(0x07, addr=0x0000, payload=[code, (0x55 - code) & 0xFF])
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
            capabilities=["battery", "dpi", "polling_rate", "pointer_speed"],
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
            "dpi": self.read_dpi(),
            "polling_hz": self._last_polling,
            "pointer_speed": win_cfg["pointer_speed"],
            "enhance_precision": win_cfg["enhance_precision"],
        }

    @classmethod
    def detect_all(cls) -> list[CompxMouse]:
        found: list[CompxMouse] = []
        seen: set[tuple[int, int]] = set()
        all_hid = hid.enumerate()

        by_pair: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for d in all_hid:
            by_pair.setdefault((d["vendor_id"], d["product_id"]), []).append(d)

        WILDCARD_MOUSE_VIDS = {
            0x373B: "ATK / VXE",
            0x3554: "Compx / Wraith",
        }

        for key, ifaces in by_pair.items():
            if key in seen:
                continue
            vid, pid = key
            # Prefer exact Compx V1 (0xFF02:0x0002 -> 17B) or ATK V2 (0xFF05 -> 64B), then any >= 0xFF00
            v1_iface = next((x for x in ifaces if x["usage_page"] == 0xFF02 and x["usage"] == 0x0002), None)
            v2_iface = next((x for x in ifaces if x["usage_page"] == 0xFF05), None)
            any_vendor = next((x for x in ifaces if x["usage_page"] >= 0xFF00), None)

            if v1_iface is not None:
                vendor_iface, pkt_size = v1_iface, 17
            elif v2_iface is not None:
                vendor_iface, pkt_size = v2_iface, 64
            elif any_vendor is not None:
                vendor_iface, pkt_size = any_vendor, 17
            else:
                continue

            if key in COMPX_MICE:
                seen.add(key)
                found.append(cls(vendor_iface["path"], vid, pid, COMPX_MICE[key], pkt_size=pkt_size))
                continue

            if vid in WILDCARD_MOUSE_VIDS:
                has_mouse_usage = any(x["usage_page"] == 0x0001 and x["usage"] == 0x0002 for x in ifaces)
                if has_mouse_usage:
                    raw_name = next((x.get("product_string") for x in ifaces if x.get("product_string")), "") or ""
                    raw_mfr = next((x.get("manufacturer_string") for x in ifaces if x.get("manufacturer_string")), "") or ""
                    clean_name = raw_name.strip() or f"{WILDCARD_MOUSE_VIDS[vid]} Mouse ({pid:04X})"
                    brand = raw_mfr.strip() or WILDCARD_MOUSE_VIDS[vid]
                    low = clean_name.lower()
                    if "atk" in low:
                        brand = "ATK"
                    elif "vxe" in low or "vgn" in low:
                        brand = "VXE / VGN"
                    elif "scyrox" in low:
                        brand = "Scyrox"
                    elif "lamzu" in low:
                        brand = "Lamzu"
                    elif "wraith" in low:
                        brand = "Wraith"
                    meta = {
                        "id": f"esports-{vid:04x}-{pid:04x}",
                        "name": clean_name,
                        "brand": brand,
                    }
                    seen.add(key)
                    found.append(cls(vendor_iface["path"], vid, pid, meta, pkt_size=pkt_size))
        return found
