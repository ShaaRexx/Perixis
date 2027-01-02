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

from core import support
from core.device_base import confirm_readback, BaseDevice, DeviceInfo, cached_battery, device_operation, device_read
from devices.protocols.hidpp import FEAT_UNIFIED_BATTERY, LOGITECH_VID, exchange, long_report
from devices.protocols.hidpp_mouse import dpi_choices, rate_codes
from devices.generic.mouse import (
    get_windows_mouse_settings,
    set_windows_enhance_precision,
    set_windows_pointer_speed,
)

HIDPP_USAGE_PAGE = 0xFF00

FEAT_BATTERY_STATUS = 0x1000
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
        self._dpi_choices = ()
        self._rate_codes = {}
        self._rate_index = None
        self._rate_read = None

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
        packet = long_report(self._dev_index, feat_idx, func_id, self._sw_id, params)
        with self._lock:
            try:
                return exchange(self._ensure_open(), packet, attempts=5, timeout_ms=300)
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
    @cached_battery
    def get_battery(self) -> dict[str, Any]:
        ub_idx = self.get_feature_index(FEAT_UNIFIED_BATTERY)
        if ub_idx is not None:
            resp = self._hidpp_req(ub_idx, 0x01)
            if resp and len(resp) >= 7 and resp[4] <= 100:
                return {"available": True, "percent": resp[4], "charging": resp[6] in (1, 2, 3)}
        bs_idx = self.get_feature_index(FEAT_BATTERY_STATUS)
        if bs_idx is not None:
            resp = self._hidpp_req(bs_idx, 0x00)
            if resp and len(resp) >= 7 and resp[4] <= 100:
                return {"available": True, "percent": resp[4], "charging": resp[6] in (1, 2, 3)}
        return {"available": False, "percent": None, "charging": False}

    def _supported_dpi(self):
        idx = self.get_feature_index(FEAT_ADJUSTABLE_DPI)
        if idx is None:
            return ()
        if not self._dpi_choices:
            self._dpi_choices = dpi_choices(self._hidpp_req(idx, 1, [0]))
        return self._dpi_choices

    @device_read
    def get_dpi(self) -> int | None:
        idx = self.get_feature_index(FEAT_ADJUSTABLE_DPI)
        if idx is None:
            return None
        reply = self._hidpp_req(idx, 2, [0])
        if not reply or len(reply) < 7 or reply[4] != 0:
            return None
        value = (reply[5] << 8) | reply[6]
        if not value and len(reply) >= 9:
            value = (reply[7] << 8) | reply[8]
        return value or None

    @device_operation
    def set_dpi(self, dpi: int) -> dict[str, Any]:
        if type(dpi) is not int or dpi not in self._supported_dpi():
            return {"ok": False, "error": "UNSUPPORTED_DPI"}
        idx = self.get_feature_index(FEAT_ADJUSTABLE_DPI)
        if idx is None or not self._hidpp_req(idx, 3, [0, dpi >> 8, dpi & 255]):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        if not confirm_readback(lambda: self.get_dpi() == dpi):
            return {"ok": False, "error": "DPI_NOT_CONFIRMED"}
        return {"ok": True, "dpi": dpi}

    def _rate_options(self):
        # 0x8061 uses indices, 0x8060 uses milliseconds. Never mix their values.
        if self._rate_codes:
            return self._rate_codes
        for feature in (FEAT_EXT_REPORT_RATE, FEAT_REPORT_RATE):
            idx = self.get_feature_index(feature)
            if idx is None:
                continue
            extended = feature == FEAT_EXT_REPORT_RATE
            codes = rate_codes(self._hidpp_req(idx, 1 if extended else 0), extended)
            if codes:
                self._rate_index = idx
                self._rate_read = 2 if extended else 1
                self._rate_codes = codes
                return codes
        return {}

    def cached_polling_rates(self):
        """None means the rate list still requires a device query."""
        return tuple(self._rate_codes) or None

    @property
    def polling_rates(self):
        return tuple(self._rate_options())

    @device_read
    def get_polling_rate(self) -> int | None:
        codes = self._rate_options()
        if not codes:
            return None
        reply = self._hidpp_req(self._rate_index, self._rate_read)
        if reply and len(reply) >= 5:
            return next((hz for hz, code in codes.items() if code == reply[4]), None)
        return None

    @device_operation
    def set_polling_rate(self, hz: int) -> dict[str, Any]:
        codes = self._rate_options()
        if type(hz) is not int or hz not in codes:
            return {"ok": False, "error": "UNSUPPORTED_POLLING_RATE"}
        if not self._hidpp_req(self._rate_index, self._rate_read + 1, [codes[hz]]):
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        if not confirm_readback(lambda: self.get_polling_rate() == hz):
            return {"ok": False, "error": "POLLING_NOT_CONFIRMED"}
        return {"ok": True, "polling_hz": hz}

    @device_operation
    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        return {"ok": True, "pointer_speed": set_windows_pointer_speed(speed)}

    @device_operation
    def set_enhance_precision(self, enabled: bool) -> dict[str, Any]:
        return {"ok": True, "enhance_precision": set_windows_enhance_precision(enabled)}

    def get_info(self) -> DeviceInfo:
        caps = list(support.WINDOWS["mouse"])
        if self.get_feature_index(FEAT_ADJUSTABLE_DPI):
            caps.append("dpi")
        if self.get_feature_index(FEAT_EXT_REPORT_RATE) or self.get_feature_index(FEAT_REPORT_RATE):
            caps.append("polling_rate")
        if self.get_feature_index(FEAT_UNIFIED_BATTERY) or self.get_feature_index(FEAT_BATTERY_STATUS):
            caps.append("battery")
        return self.identity(caps)

    def identity(self, capabilities: list[str] | None = None) -> DeviceInfo:
        """Label a battery sample without re-probing sensor features."""
        return DeviceInfo(
            id=self.meta["id"],
            name=self.meta["name"],
            brand="Logitech",
            category="mouse",
            vendor_id=LOGITECH_VID,
            product_id=self.product_id,
            connected=True,
            capabilities=capabilities or [],
            extra={"family": "logitech_hidpp_mouse"},
        )

    def overview_stats(self) -> dict[str, Any]:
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
        return {**failure, "capabilities": caps, "dpi": dpi, "polling_hz": hz}

    @device_operation
    def get_state(self) -> dict[str, Any]:
        win_cfg = get_windows_mouse_settings()
        stats = self.overview_stats()
        choices = self._supported_dpi() if "dpi" in stats["capabilities"] else ()
        if "dpi" in stats["capabilities"] and (len(choices) < 2 or stats["dpi"] not in choices):
            stats["capabilities"].remove("dpi")
            stats["capabilities"].append("dpi_read")
        return {
            **stats,
            "dpi_choices": choices,
            "id": self.meta["id"],
            "name": self.meta["name"],
            "family": "logitech_hidpp_mouse",
            "polling_rates": self.polling_rates if "polling_rate" in stats["capabilities"] else (),
            "battery": self.get_battery(),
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
