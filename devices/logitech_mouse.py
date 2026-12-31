"""Logitech G Wireless Mouse family adapter (HID++ 2.0).

Supports:
- Logitech G PRO X Superlight 1 & 2, G305, G502 X Lightspeed, G703, G903
- Live Battery % & Charging (Unified Battery 0x1004 / Battery Status 0x1000)
- Hardware DPI read/write (Adjustable DPI 0x2201)
- Hardware Polling Rate (Report Rate 0x8060 / Extended 0x8061)
- Windows Pointer Speed & Enhance Pointer Precision
"""
from __future__ import annotations

import threading
import time
from typing import Any

import hid

from core.device_base import BaseDevice, DeviceInfo, device_operation, device_read, drain_reports, require_write
from devices.wraith_w1 import (
    _get_windows_mouse_settings,
    _set_windows_enhance_precision,
    _set_windows_pointer_speed,
)

LOGITECH_VID = 0x046D
HIDPP_USAGE_PAGE = 0xFF00

FEAT_BATTERY_STATUS = 0x1000
FEAT_UNIFIED_BATTERY = 0x1004
FEAT_ADJUSTABLE_DPI = 0x2201
FEAT_REPORT_RATE = 0x8060
FEAT_EXT_REPORT_RATE = 0x8061

LOGITECH_MICE: dict[int, dict[str, str]] = {
    0xC547: {"id": "logi-gpx-superlight", "name": "Logitech G PRO X Superlight"},
    0xC094: {"id": "logi-gpx-superlight-wired", "name": "Logitech G PRO X Superlight"},
    0xC54D: {"id": "logi-gpx-superlight-2", "name": "Logitech G PRO X Superlight 2"},
    0xC53F: {"id": "logi-g305", "name": "Logitech G305 Lightspeed"},
    0xC545: {"id": "logi-g502x", "name": "Logitech G502 X Lightspeed"},
    0xC095: {"id": "logi-g502x-wired", "name": "Logitech G502 X"},
    0xC539: {"id": "logi-gpro-g703", "name": "Logitech G Lightspeed Mouse"},
}


class LogitechGMouse(BaseDevice):
    """HID++ 2.0 controller for Logitech G wireless/wired gaming mice."""

    def __init__(self, hid_path: bytes, product_id: int, meta: dict[str, str]):
        self.hid_path = hid_path
        self.product_id = product_id
        self.meta = meta
        self._lock = threading.Lock()
        self._dev: hid.device | None = None
        self._feature_cache: dict[int, int] = {}
        self._dev_index = 0x01  # Lightspeed receiver slot 1 (0xFF for wired)
        if product_id in (0xC094, 0xC095):
            self._dev_index = 0xFF
        self._sw_id = 0x0B
        self._missing_until = {}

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

    def _hidpp_req(self, feat_idx: int, func_id: int, params: list[int] | None = None) -> list[int] | None:
        params = params or []
        func_sw = ((func_id & 0x0F) << 4) | (self._sw_id & 0x0F)
        pkt = ([0x11, self._dev_index, feat_idx & 0xFF, func_sw] + list(params) + [0] * 20)[:20]
        with self._lock:
            try:
                dev = self._ensure_open()
                drain_reports(dev, 64)
                require_write(dev.write(pkt), len(pkt))
                for _ in range(5):
                    resp = dev.read(64, timeout_ms=300)
                    if not resp:
                        return None
                    if len(resp) >= 6 and resp[0] == 0x11 and resp[2] == 0xFF:
                        return None
                    if len(resp) >= 4 and resp[0] == 0x11 and resp[1:4] == pkt[1:4]:
                        return list(resp)
            except Exception:
                self._close_hid_locked()
            return None

    def get_feature_index(self, feature_id: int) -> int | None:
        if feature_id in self._feature_cache:
            return self._feature_cache[feature_id]
        if self._missing_until.get(feature_id, 0) > time.monotonic():
            return None
        resp = self._hidpp_req(0x00, 0x00, [(feature_id >> 8) & 0xFF, feature_id & 0xFF, 0x00])
        if resp and len(resp) >= 5 and resp[4] != 0x00:
            self._feature_cache[feature_id] = resp[4]
            return resp[4]
        self._missing_until[feature_id] = time.monotonic() + 10
        return None

    @device_operation
    def get_battery(self) -> dict[str, Any]:
        ub_idx = self.get_feature_index(FEAT_UNIFIED_BATTERY)
        if ub_idx is not None:
            resp = self._hidpp_req(ub_idx, 0x01)
            if resp and len(resp) >= 7:
                return {"available": True, "percent": min(100, resp[4]), "charging": resp[6] in (1, 2, 3)}
        bs_idx = self.get_feature_index(FEAT_BATTERY_STATUS)
        if bs_idx is not None:
            resp = self._hidpp_req(bs_idx, 0x00)
            if resp and len(resp) >= 7:
                return {"available": True, "percent": min(100, resp[4]), "charging": resp[6] in (1, 2, 3)}
        return {"available": False, "percent": None, "charging": False}

    @device_read
    def get_dpi(self) -> int | None:
        dpi_idx = self.get_feature_index(FEAT_ADJUSTABLE_DPI)
        if dpi_idx is None:
            return None
        resp = self._hidpp_req(dpi_idx, 0x02, [0x00])  # getSensorDpi(sensor=0)
        if resp and len(resp) >= 7:
            return (resp[5] << 8) | resp[6]
        return None

    @device_operation
    def set_dpi(self, dpi: int) -> dict[str, Any]:
        clamped = max(100, min(32000, round(int(dpi) / 50) * 50))
        dpi_idx = self.get_feature_index(FEAT_ADJUSTABLE_DPI)
        if dpi_idx is None:
            return {"ok": False, "error": "DPI özelliği (0x2201) bulunamadı"}
        resp = self._hidpp_req(dpi_idx, 0x03, [0x00, (clamped >> 8) & 0xFF, clamped & 0xFF])
        return {"ok": bool(resp), "dpi": clamped}

    @device_read
    def get_polling_rate(self) -> int | None:
        rr_idx = self.get_feature_index(FEAT_REPORT_RATE)
        if rr_idx is None:
            return None
        resp = self._hidpp_req(rr_idx, 0x01)
        if resp and len(resp) >= 5 and resp[4] > 0:
            return round(1000 / resp[4])
        return None

    @device_operation
    def set_polling_rate(self, hz: int) -> dict[str, Any]:
        hz = int(hz)
        if hz not in self.polling_rates:
            return {"ok": False, "error": "Geçersiz polling rate"}
        rr_idx = self.get_feature_index(FEAT_REPORT_RATE)
        if rr_idx is None:
            return {"ok": False, "error": "Polling rate özelliği bulunamadı"}
        ms = max(1, round(1000 / hz))
        resp = self._hidpp_req(rr_idx, 0x02, [ms])
        return {"ok": bool(resp), "polling_hz": hz}

    @device_operation
    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        return {"ok": True, "pointer_speed": _set_windows_pointer_speed(speed)}

    @device_operation
    def set_enhance_precision(self, enabled: bool) -> dict[str, Any]:
        return {"ok": True, "enhance_precision": _set_windows_enhance_precision(enabled)}

    polling_rates = (125, 250, 500, 1000)

    def get_info(self) -> DeviceInfo:
        caps = ["pointer_speed", "enhance_precision"]
        if self.get_feature_index(FEAT_ADJUSTABLE_DPI):
            caps.append("dpi")
        if self.get_feature_index(FEAT_REPORT_RATE):
            caps.append("polling_rate")
        if self.get_feature_index(FEAT_UNIFIED_BATTERY) or self.get_feature_index(FEAT_BATTERY_STATUS):
            caps.append("battery")
        return DeviceInfo(
            id=self.meta["id"],
            name=self.meta["name"],
            brand="Logitech",
            category="mouse",
            vendor_id=LOGITECH_VID,
            product_id=self.product_id,
            connected=True,
            capabilities=caps,
            extra={"family": "logitech_hidpp_mouse"},
        )

    @device_operation
    def get_state(self) -> dict[str, Any]:
        win_cfg = _get_windows_mouse_settings()
        caps = self.get_info().capabilities
        dpi = self.get_dpi() if "dpi" in caps else None
        hz = self.get_polling_rate() if "polling_rate" in caps else None
        failure = {}
        if isinstance(dpi, dict):
            failure, dpi = dpi, None
            caps.remove("dpi")
        if isinstance(hz, dict):
            failure, hz = hz, None
            caps.remove("polling_rate")
        return {
            **failure,
            "capabilities": caps,
            "id": self.meta["id"],
            "name": self.meta["name"],
            "family": "logitech_hidpp_mouse",
            "polling_rates": self.polling_rates,
            "battery": self.get_battery(),
            "dpi": dpi,
            "polling_hz": hz,
            "pointer_speed": win_cfg["pointer_speed"],
            "enhance_precision": win_cfg["enhance_precision"],
        }

    @classmethod
    def detect_all(cls, interfaces=None) -> list[LogitechGMouse]:
        found: list[LogitechGMouse] = []
        seen: set[int] = set()
        for d in (hid.enumerate(LOGITECH_VID) if interfaces is None else interfaces):
            if d["vendor_id"] != LOGITECH_VID:
                continue
            pid = d["product_id"]
            if pid in LOGITECH_MICE and pid not in seen:
                if d["usage_page"] in (0xFF00, 0xFF43) and d["usage"] in (0x0002, 0x0202, 0x0001):
                    seen.add(pid)
                    found.append(cls(d["path"], pid, LOGITECH_MICE[pid]))
        return found
