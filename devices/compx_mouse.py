"""Compx / ATK / VXE / WebHID Esports Mouse family adapter (writes require explicit model verification).

Supports popular esports mice:
- ATK F1 / X1 / Z1 / U2 / A9, VXE R1 / Mad R, VGN Dragonfly, Scyrox V8/V6,
  Ninjutso Sora V2, Attack Shark X3/R1, Darmoshark M3, Lamzu Atlantis/Maya, Wraith W1 SE
- Live Battery % & Charging (Report ID 0x08, cmd 0x04 via Output/Input + Feature fallback)
- 4-Stage Hardware DPI read/write + active stage switch (EEPROM 0x0004 & 0x000C..0x001B)
- Polling Rate (125 / 250 / 500 / 1000 / 2000 / 4000 / 8000 Hz) (EEPROM 0x0000)
- Lift-Off Distance (1 mm / 2 mm) (EEPROM 0x000A)
- Debounce (0–20 ms), Motion Sync, Ripple Control, Angle Snapping, Sleep Timer (EEPROM 0x00A9 / 0x00B5)
- Windows Pointer Speed & Enhance Pointer Precision
"""
from __future__ import annotations

import threading
import time
from typing import Any

import hid

from core.device_base import BaseDevice, DeviceInfo, device_operation, device_read, require_write
from devices.wraith_w1 import (
    _get_windows_mouse_settings,
    _set_windows_enhance_precision,
    _set_windows_pointer_speed,
)

COMPX_MICE: dict[tuple[int, int], dict[str, Any]] = {
    # --- VXE / VGN ---
    (0x373B, 0x1085): {"id": "vxe-r1-1k", "name": "VXE R1 / Mouse (1K Wireless)", "brand": "VXE / VGN"},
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
    # --- WLmouse (Wraith Esports) ---
    (0x36A7, 0xA887): {"id": "wlmouse-beastx-8k", "name": "WLmouse Beast X / Mini (8K)", "brand": "WLmouse"},
    (0x36A7, 0xA882): {"id": "wlmouse-beastx-max", "name": "WLmouse Beast X Max", "brand": "WLmouse"},
    # --- Pulsar (Wraith Esports) ---
    (0x3710, 0x1401): {"id": "pulsar-xlite", "name": "Pulsar Xlite V3 / V4", "brand": "Pulsar"},
    (0x3710, 0x1402): {"id": "pulsar-x2", "name": "Pulsar X2 / X2V2", "brand": "Pulsar"},
    (0x3710, 0x1403): {"id": "pulsar-x2h", "name": "Pulsar X2H", "brand": "Pulsar"},
    (0x3710, 0x1404): {"id": "pulsar-x2a", "name": "Pulsar X2A", "brand": "Pulsar"},
    (0x3710, 0x3401): {"id": "pulsar-xlite-v4", "name": "Pulsar Xlite V4 (8K)", "brand": "Pulsar"},
    (0x3710, 0x3406): {"id": "pulsar-x2-v3", "name": "Pulsar X2 V3 / eS", "brand": "Pulsar"},
    (0x3710, 0x3409): {"id": "pulsar-x3", "name": "Pulsar X3", "brand": "Pulsar"},
    (0x3710, 0x5403): {"id": "pulsar-8k-dongle", "name": "Pulsar 8K Wireless Mouse", "brand": "Pulsar"},
    (0x25A7, 0xFA7B): {"id": "pulsar-x2-v1", "name": "Pulsar X2 Wireless", "brand": "Pulsar"},
    (0x25A7, 0xFA7C): {"id": "pulsar-x2-v1-d", "name": "Pulsar X2 Wireless", "brand": "Pulsar"},
    # --- Zaopin / MCHOSE (Wraith Esports) ---
    (0x3554, 0xF526): {"id": "zaopin-z2", "name": "Zaopin Z2 Wireless", "brand": "Zaopin"},
    (0x3554, 0xF527): {"id": "zaopin-z2-8k", "name": "Zaopin Z2 / ZPW (4K/8K)", "brand": "Zaopin"},
    (0x3837, 0x1014): {"id": "mchose-a5-v3", "name": "MCHOSE A5 / A7 Wireless", "brand": "MCHOSE"},
    (0x3837, 0x1016): {"id": "mchose-v7", "name": "MCHOSE V7 / L7 Wireless", "brand": "MCHOSE"},
    (0x3837, 0x1018): {"id": "mchose-g3", "name": "MCHOSE G3 / K7 Wireless", "brand": "MCHOSE"},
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
    """Full hardware HID controller for Compx / ATK / VXE / WebHID esports mice."""

    def __init__(
        self,
        hid_path: bytes,
        vendor_id: int,
        product_id: int,
        meta: dict[str, Any],
        pkt_size: int = 17,
        alt_paths: list[tuple[bytes, int]] | None = None,
    ):
        self.hid_path = hid_path
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.meta = meta
        self._known = (vendor_id, product_id) in COMPX_MICE
        # Detection alone is insufficient. Only bundled, independently verified entries may opt in.
        model = COMPX_MICE.get((vendor_id, product_id), {})
        self.hw_write_verified = model.get("hw_write_verified") is True
        self.pkt_size = pkt_size
        self._alt_paths: list[tuple[bytes, int]] = alt_paths or []
        self._lock = threading.Lock()
        self._dev: hid.device | None = None
        self._last_polling = 1000
        self._active_stage = 0
        self._battery_ts = float("-inf")
        self._dpi_ts = float("-inf")
        self._dpi_slots = [400, 800, 1600, 3200]
        self._lod_mm = 1
        self._debounce_ms = 2
        self._motion_sync = True
        self._ripple = False
        self._angle_snap = False
        self._sleep_sec = 300
        self._last_battery: dict[str, Any] = {"available": False, "percent": None, "charging": False}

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

    def _try_xfer_on_dev(self, dev: hid.device, pkt: list[int], size: int) -> list[int] | None:
        try:
            written = dev.write(pkt)
            if written == len(pkt):
                resp = dev.read(size, timeout_ms=140)
                if resp and len(resp) >= 8:
                    return list(resp)
        except Exception:
            pass
        try:
            require_write(dev.send_feature_report(pkt), len(pkt))
            time.sleep(0.03)
            resp = dev.get_feature_report(0x08, size)
            if resp and len(resp) >= 8:
                return list(resp)
        except Exception:
            pass
        return None

    def _compx_xfer(self, cmd: int, addr: int = 0, payload: list[int] | None = None, read_len: int | None = None) -> list[int] | None:
        if not self._known or (not self.hw_write_verified and (cmd not in (0x04, 0x08) or payload)):
            return None
        payload = payload or []
        data_len = read_len if read_len is not None else len(payload)
        base_pkt = [0x08, cmd & 0xFF, 0x00, (addr >> 8) & 0xFF, addr & 0xFF, data_len & 0xFF] + payload

        with self._lock:
            pkt = _compx_checksum(base_pkt, self.pkt_size)
            try:
                dev = self._ensure_open()
                resp = self._try_xfer_on_dev(dev, pkt, self.pkt_size)
                if resp is not None:
                    return resp
            except Exception:
                self._close_hid_locked()

            # Auto-switch to an alternate vendor HID pipe (e.g. 0xFF04 / 0xFF05 on VXE/ATK 1K/8K dongles)
            for alt_path, alt_size in list(self._alt_paths):
                if alt_path == self.hid_path:
                    continue
                alt_dev = None
                try:
                    alt_dev = hid.device()
                    alt_dev.open_path(alt_path)
                    alt_dev.set_nonblocking(False)
                    alt_pkt = _compx_checksum(base_pkt, alt_size)
                    resp = self._try_xfer_on_dev(alt_dev, alt_pkt, alt_size)
                    if resp is not None:
                        if self._dev is not None:
                            try:
                                self._dev.close()
                            except Exception:
                                pass
                        self.hid_path = alt_path
                        self.pkt_size = alt_size
                        self._dev = alt_dev
                        return resp
                    alt_dev.close()
                except Exception:
                    if alt_dev is not None:
                        try:
                            alt_dev.close()
                        except Exception:
                            pass
        return None

    def _write_pair(self, addr: int, val: int) -> bool:
        if not self.hw_write_verified:
            return False
        v = val & 0xFF
        response = self._compx_xfer(0x07, addr=addr, payload=[v, (0x55 - v) & 0xFF])
        return bool(response and len(response) >= 2 and response[:2] == [0x08, 0x07])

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
        resp = self._compx_xfer(0x04)
        if resp and len(resp) >= 8 and resp[1] == 0x04:
            pct = resp[6]
            charging = resp[7] == 1
            if 0 <= pct <= 100 and (pct > 0 or charging):
                return {"available": True, "percent": pct, "charging": charging}
        return {"available": False, "percent": None, "charging": False}

    polling_rates = tuple(sorted(COMPX_POLL_MAP))

    @device_read
    def read_dpi_slots(self, force: bool = False) -> list[dict[str, int]]:
        now = time.monotonic()
        if not force and (now - self._dpi_ts) < 12.0:
            return [{"slot": i, "dpi": self._dpi_slots[i]} for i in range(4)]
        self._dpi_ts = float("-inf")
        slots = []
        try:
            st = self._compx_xfer(0x08, addr=0x0004, read_len=2)
            if st and len(st) >= 8 and st[1] == 0x08:
                stage = max(0, min(3, st[6]))
            else:
                return []
            for slot in range(4):
                dr = self._compx_xfer(0x08, addr=0x000C + slot * 4, read_len=4)
                if dr and len(dr) >= 10 and dr[1] == 0x08:
                    x_lo = dr[6]
                    hi = (dr[8] >> 2) & 0x03
                    dpi = (((hi << 8) | x_lo) + 1) * 50
                    if 50 <= dpi <= 30000:
                        slots.append(dpi)
        except Exception:
            return []
        if len(slots) != 4:
            return []
        self._dpi_slots = slots
        self._active_stage = stage
        self._dpi_ts = now
        return [{"slot": i, "dpi": self._dpi_slots[i]} for i in range(4)]

    @device_operation
    def set_dpi_slot(self, slot: int, dpi: int) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        slot = max(0, min(3, int(slot)))
        clamped = max(50, min(26000, round(int(dpi) / 50) * 50))
        code = max(0, (clamped // 50) - 1)
        lo = code & 0xFF
        hi_bits = (code >> 8) & 0x03
        hi_byte = (hi_bits << 2) | (hi_bits << 6)
        chk = (0x55 - ((lo + lo + hi_byte) & 0xFF)) & 0xFF
        response = self._compx_xfer(0x07, addr=0x000C + slot * 4, payload=[lo, lo, hi_byte, chk])
        if not response or len(response) < 2 or response[:2] != [0x08, 0x07]:
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._dpi_slots[slot] = clamped
        return {"ok": True, "slot": slot, "dpi": clamped}

    @device_operation
    def set_dpi(self, dpi: int) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        return self.set_dpi_slot(self._active_stage, dpi)

    @device_operation
    def switch_dpi_slot(self, slot: int) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        slot = max(0, min(3, int(slot)))
        if not self._write_pair(0x0004, slot):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._active_stage = slot
        return {"ok": True, "active_dpi_slot": slot}

    @device_operation
    def set_polling_rate(self, hz: int) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        hz = int(hz)
        code = COMPX_POLL_MAP.get(hz)
        if code is None:
            return {"ok": False, "error": f"Geçersiz polling rate: {hz}"}
        if not self._write_pair(0x0000, code):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._last_polling = hz
        return {"ok": True, "polling_hz": hz}

    @device_operation
    def set_lod(self, mm: float) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        val = 1 if float(mm) <= 1.0 else 2
        if not self._write_pair(0x000A, val):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._lod_mm = val
        return {"ok": True, "lod_mm": val}

    @device_operation
    def set_debounce(self, ms: int) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        clamped = max(0, min(20, int(ms)))
        if not self._write_pair(0x00A9, clamped):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._debounce_ms = clamped
        return {"ok": True, "debounce_ms": clamped}

    @device_operation
    def set_motion_sync(self, enabled: bool) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        if not self._write_pair(0x00AB, 1 if enabled else 0):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._motion_sync = bool(enabled)
        return {"ok": True, "motion_sync": self._motion_sync}

    @device_operation
    def set_ripple(self, enabled: bool) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        if not self._write_pair(0x00B1, 1 if enabled else 0):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._ripple = bool(enabled)
        return {"ok": True, "ripple": self._ripple}

    @device_operation
    def set_angle_snap(self, enabled: bool) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        if not self._write_pair(0x00AF, 1 if enabled else 0):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._angle_snap = bool(enabled)
        return {"ok": True, "angle_snap": self._angle_snap}

    @device_operation
    def set_sleep_timer(self, seconds: int) -> dict[str, Any]:
        if not self.hw_write_verified:
            return {"ok": False, "error": "HID_UNVERIFIED"}
        sec = max(30, min(900, int(seconds)))
        if not self._write_pair(0x00B5, max(1, sec // 10)):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._sleep_sec = sec
        return {"ok": True, "sleep_timer_s": sec}

    @device_operation
    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        return {"ok": True, "pointer_speed": _set_windows_pointer_speed(speed)}

    @device_operation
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
            capabilities=["pointer_speed", "enhance_precision"] + (["battery"] if self._known else []) +
                         (["dpi", "dpi_slot", "polling_rate", "lod", "motion_sync", "debounce",
                           "ripple", "angle_snap", "sleep"] if self.hw_write_verified else []),
            extra={"hw_write_verified": self.hw_write_verified, "family": "compx_mouse"},
        )

    @device_operation
    def get_state(self) -> dict[str, Any]:
        win_cfg = _get_windows_mouse_settings()
        slots = self.read_dpi_slots() if self.hw_write_verified else []
        if isinstance(slots, dict):
            return {**slots, "id": self.meta["id"], "family": "compx_mouse",
                    "capabilities": ["pointer_speed", "enhance_precision", "battery"],
                    "battery": self.get_battery(), **win_cfg}
        return {
            "capabilities": self.get_info().capabilities,
            "id": self.meta["id"],
            "name": self.meta["name"],
            "brand": self.meta["brand"],
            "family": "compx_mouse",
            "hw_write_verified": self.hw_write_verified,
            "battery": self.get_battery(),
            "dpi": self._dpi_slots[self._active_stage] if slots else None,
            "polling_rates": self.polling_rates if self.hw_write_verified else [],
            "active_dpi_slot": self._active_stage,
            "dpi_slots": slots,
            "polling_hz": self._last_polling,
            "lod_mm": self._lod_mm,
            "debounce_ms": self._debounce_ms,
            "motion_sync": self._motion_sync,
            "ripple": self._ripple,
            "angle_snap": self._angle_snap,
            "sleep_timer_s": self._sleep_sec,
            "pointer_speed": win_cfg["pointer_speed"],
            "enhance_precision": win_cfg["enhance_precision"],
        }

    @classmethod
    def detect_all(cls, interfaces=None) -> list[CompxMouse]:
        found: list[CompxMouse] = []
        seen: set[tuple[int, int]] = set()
        all_hid = hid.enumerate() if interfaces is None else interfaces

        by_pair: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for d in all_hid:
            by_pair.setdefault((d["vendor_id"], d["product_id"]), []).append(d)

        WILDCARD_MOUSE_VIDS = {
            0x373B: "ATK / VXE",
            0x3554: "Compx / Wraith",
            0x36A7: "WLmouse",
            0x3710: "Pulsar",
            0x3837: "MCHOSE",
            0x3367: "Endgame Gear",
        }

        # Known non-mouse VID:PIDs that share Compx/ATK VIDs (e.g. AULA F75/Compx 2.4G wireless keyboard, ATK N9 Ultra headset)
        NON_MOUSE_PAIRS = {
            (0x3554, 0xFA09),  # Compx 2.4G Wireless Keyboard Receiver (AULA F75 / F87 / F99 / MCHOSE / Ajazz)
            (0x373B, 0x1204),  # ATK Neptune N9 Ultra Headset Dongle
        }

        for key, ifaces in by_pair.items():
            if key in seen or key in NON_MOUSE_PAIRS:
                continue
            vid, pid = key
            v1_iface = next((x for x in ifaces if x["usage_page"] == 0xFF02 and x["usage"] == 0x0002), None)
            v2_iface = next((x for x in ifaces if x["usage_page"] == 0xFF05), None)
            v4_iface = next((x for x in ifaces if x["usage_page"] == 0xFF04 and x["usage"] == 0x0002), None)
            any_vendor = next((x for x in ifaces if x["usage_page"] >= 0xFF00), None)

            if v1_iface is not None:
                vendor_iface, pkt_size = v1_iface, 17
            elif v2_iface is not None:
                vendor_iface, pkt_size = v2_iface, 64
            elif v4_iface is not None:
                vendor_iface, pkt_size = v4_iface, 17
            elif any_vendor is not None:
                vendor_iface, pkt_size = any_vendor, 17
            else:
                continue

            alt_paths: list[tuple[bytes, int]] = []
            for cand, sz in ((v1_iface, 17), (v4_iface, 17), (v2_iface, 64)):
                if cand is not None and cand["path"] != vendor_iface["path"]:
                    alt_paths.append((cand["path"], sz))

            if key in COMPX_MICE:
                seen.add(key)
                found.append(cls(vendor_iface["path"], vid, pid, COMPX_MICE[key], pkt_size=pkt_size, alt_paths=alt_paths))
                continue

            if vid in WILDCARD_MOUSE_VIDS:
                has_mouse_usage = any(x["usage_page"] == 0x0001 and x["usage"] == 0x0002 for x in ifaces)
                kbd_iface_count = sum(1 for x in ifaces if x["usage_page"] == 0x0001 and x["usage"] == 0x0006)
                has_keyboard_usage = kbd_iface_count > 0
                raw_name = next((x.get("product_string") for x in ifaces if x.get("product_string")), "") or ""
                raw_mfr = next((x.get("manufacturer_string") for x in ifaces if x.get("manufacturer_string")), "") or ""
                combined_low = f"{raw_mfr} {raw_name}".lower()

                # Never misclassify ATK/Compx headsets or wireless keyboards (which share VID 0x373B / 0x3554
                # and often expose a secondary virtual pointer HID interface for macros/media) as a mouse!
                NON_MOUSE_KWS = (
                    "headset", "headphone", "audio", "neptune", "n9", "mercury", "siren",
                    "mic", "earphone", "keyboard", "kb", "mad6", "mad68", "mad60",
                    "atk68", "atk75", "rs7", "edge60", "w75", "gamepad", "controller",
                )
                # Boot Keyboard + NKRO Keyboard (>=2 keyboard interfaces) without "mouse" in name is ALWAYS a keyboard!
                if kbd_iface_count >= 2 and "mouse" not in combined_low:
                    continue
                MOUSE_HINT_KWS = ("mouse", "8k", "4k", "pro", "ultra", "max", "mini", "air", "se", "dragonfly", "mad r", "scyrox", "sora", "beast", "atlantis", "maya")
                if any(kw in combined_low for kw in NON_MOUSE_KWS):
                    continue
                if has_keyboard_usage and not any(kw in combined_low for kw in MOUSE_HINT_KWS):
                    continue

                if has_mouse_usage:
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
                    found.append(cls(vendor_iface["path"], vid, pid, meta, pkt_size=pkt_size, alt_paths=alt_paths))
        return found
