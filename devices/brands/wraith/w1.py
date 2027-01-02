"""Wraith W1 / W1 Freestyle (PixArt 8K / PAW3950) native HID adapter.

Communicates directly with the Wraith W1 wireless dongle (0x093A:0x522C) or
wired mouse (0x093A:0x622C) over HID UsagePage 0xFF05 using Feature Report 0x09.

Supports:
- Live Battery % & Charging state (via input report status)
- 4-Stage DPI read/write (50 - 30,000 DPI in 50 DPI steps) + Active DPI slot switching
- Polling Rate read/write (125, 250, 500, 1000, 2000, 4000, 8000 Hz)
- Lift-Off Distance (LOD: 0.7 / 1 / 2 mm)
- Motion Sync, Angle Snapping, Ripple Control
- Debounce time (0 - 30 ms) & Sleep Timer
- Windows Pointer Speed (1 - 20) & Enhance Pointer Precision
"""
from __future__ import annotations

import threading
import time
from typing import Any

import hid

from core import support
from core.device_base import confirm_readback, BaseDevice, DeviceInfo, device_operation, device_read, require_write
from devices.generic.mouse import (
    get_windows_mouse_settings,
    set_windows_enhance_precision,
    set_windows_pointer_speed,
)

PIXART_VID = 0x093A
WRAITH_W1_PIDS = (0x522C, 0x622C)  # Wireless 8K dongle, Wired
W1_USAGE_PAGE = 0xFF05
REPORT_ID = 0x09

POLLING_TO_CODE = {1000: 0, 500: 1, 250: 2, 125: 3, 8000: 4, 4000: 5, 2000: 6}
CODE_TO_POLLING = {v: k for k, v in POLLING_TO_CODE.items()}

LOD_TO_CODE = {1: 0, 2: 1, 0.7: 2}
CODE_TO_LOD = {0: 1, 1: 2, 2: 0.7}

def _pad8(cmd: int, *args: int) -> list[int]:
    buf = [cmd & 0xFF] + [a & 0xFF for a in args]
    return (buf + [0] * 8)[:8]


class WraithW1(BaseDevice):
    """Native HID controller for Wraith W1 / W1 Freestyle (PixArt PAW3950)."""

    def __init__(self, hid_path: bytes, product_id: int = 0x522C, product_name: str = "Wraith W1 Freestyle"):
        self.hid_path = hid_path
        self.product_id = product_id
        self.product_name = (product_name or "Wraith W1 Freestyle").strip()
        self._lock = threading.Lock()
        self._dev: hid.device | None = None
        self._initialized = False
        self._last_status: dict[str, Any] = {}
        self.on_status = None
        self._stop_reader = threading.Event()
        self._reader_thread: threading.Thread | None = None
        self._device_hw: dict[str, Any] = {
            "is_8k": True,
            "max_dpi": 30000,
            "supports_lod_07": True,
            "connection_mode": "8k" if product_id == 0x522C else "wired",
            "sensor": "PAW3950 30K",
        }
        self._status_ts = float("-inf")
        self._last_status_request = float("-inf")
        self._dpi_ts = float("-inf")
        self._dpi_cache = []
        self._start_input_listener()

    def _start_input_listener(self) -> None:
        """Continuously listen for W1 input reports (report ID 9) carrying live battery & status."""
        if self._reader_thread and self._reader_thread.is_alive():
            return
        self._stop_reader.clear()

        def _loop():
            rdev: hid.device | None = None
            try:
                rdev = hid.device()
                rdev.open_path(self.hid_path)
                rdev.set_nonblocking(False)
                while not self._stop_reader.is_set():
                    pkt = rdev.read(64, timeout_ms=500)
                    if pkt and len(pkt) >= 7:
                        previous = self._last_status if time.monotonic() - self._status_ts < 10 else None
                        current = self._parse_input_report(pkt)
                        if current and current != previous and self.on_status and not self._stop_reader.is_set():
                            try:
                                self.on_status(current)
                            except Exception as exc:
                                print(f"[WraithW1] status delivery failed: {exc}")
            except Exception as exc:
                print(f"[WraithW1] input listener stopped: {exc}")
            finally:
                if rdev is not None:
                    try:
                        rdev.close()
                    except Exception:
                        pass

        self._reader_thread = threading.Thread(target=_loop, name="WraithW1Reader", daemon=True)
        self._reader_thread.start()

    def _parse_input_report(self, raw: list[int]) -> dict[str, Any] | None:
        """Parse W1 input report #9 (matches Qr() in w1.software)."""
        data = list(raw[1:]) if (len(raw) >= 10 and raw[0] == REPORT_ID) else list(raw)
        if len(data) < 7:
            return None
        charging = bool(data[0] & 0x80)
        battery_pct = data[0] & 0x7F
        battery_valid = battery_pct <= 100 and (battery_pct > 0 or charging)
        polling_code = data[1] & 0x0F
        dpi_slot = (data[1] >> 4) & 0x0F
        if dpi_slot >= 4 or polling_code not in CODE_TO_POLLING:
            return None
        debounce = data[2] & 0x3F
        # The input report has only the low DPI byte. Use the last verified
        # stage table for high DPI, never invent high bits.
        dpi_step = data[4]
        active_dpi = (dpi_step + 1) * 50
        if dpi_slot < len(self._dpi_cache):
            known = self._dpi_cache[dpi_slot]["dpi"]
            if (known // 50 - 1) & 0xff == dpi_step:
                active_dpi = known
        lod_code = (data[6] >> 4) & 0x0F

        parsed = {
            "battery_available": battery_valid,
            "battery_percent": battery_pct if battery_valid else None,
            "charging": battery_valid and charging,
            "active_dpi_slot": dpi_slot,
            "active_dpi": active_dpi,
            "polling_hz": CODE_TO_POLLING.get(polling_code),
            "debounce": debounce,
            "lod_mm": CODE_TO_LOD.get(lod_code, 1),
            "ripple": bool(data[6] & 4),
            "angle_snap": bool(data[6] & 2),
            "motion_sync": bool(data[6] & 1),
        }
        self._last_status = parsed
        self._status_ts = time.monotonic()
        return parsed

    def _ensure_open(self) -> hid.device:
        if self._dev is None:
            dev = hid.device()
            dev.open_path(self.hid_path)
            dev.set_nonblocking(False)
            self._dev = dev
        return self._dev

    def close(self) -> None:
        self._stop_reader.set()
        if self._reader_thread and self._reader_thread is not threading.current_thread():
            self._reader_thread.join(timeout=0.6)
        with self._lock:
            self._close_hid_locked()
            self._initialized = False

    def _send_cmd(self, payload8: list[int]) -> None:
        with self._lock:
            dev = self._ensure_open()
            packet = [REPORT_ID] + payload8[:8]
            try:
                require_write(dev.send_feature_report(packet), len(packet))
            except Exception:
                self._close_hid_locked()
                self._initialized = False
                raise

    def _query_cmd(self, payload8: list[int], retries: int = 2) -> list[int] | None:
        """Send an 8-byte feature report command and read back matching feature report."""
        cmd = payload8[0]
        with self._lock:
            try:
                dev = self._ensure_open()
                for attempt in range(retries):
                    if attempt > 0:
                        time.sleep(0.02)
                    packet = [REPORT_ID] + payload8[:8]
                    require_write(dev.send_feature_report(packet), len(packet))
                    time.sleep(0.015)
                    resp = dev.get_feature_report(REPORT_ID, 9)
                    if resp and len(resp) >= 4:
                        if (resp[0] == REPORT_ID and resp[1] == cmd
                                and (cmd not in (137, 138, 140) or resp[2] == payload8[1])):
                            return list(resp)
            except Exception as exc:
                print(f"[WraithW1] _query_cmd({cmd}) error: {exc}")
                self._close_hid_locked()
            return None

    def init_device(self) -> bool:
        """Send READ_INIT (0x8F) and parse hardware capabilities."""
        if self._initialized:
            return True
        with self._lock:
            try:
                dev = self._ensure_open()
                packet = [REPORT_ID] + _pad8(143)
                require_write(dev.send_feature_report(packet), len(packet))
                for _ in range(5):
                    time.sleep(0.03)
                    resp = dev.get_feature_report(REPORT_ID, 9)
                    if resp and len(resp) >= 8 and resp[1] == 143:
                        mode_byte = resp[4]
                        if self.product_id == 0x622C:
                            conn_mode = "wired"
                            is_8k = mode_byte == 2
                            sensor_byte = resp[5] if mode_byte == 0 else resp[6]
                        else:
                            conn_mode = "8k" if mode_byte == 2 else "1k"
                            is_8k = mode_byte == 2
                            sensor_byte = resp[6]
                        max_dpi = 30000 if sensor_byte == 241 else 26000
                        self._device_hw = {
                            "is_8k": is_8k,
                            "max_dpi": max_dpi,
                            "supports_lod_07": True,
                            "connection_mode": conn_mode,
                            "sensor": "PAW3950 30K" if sensor_byte == 241 else "PAW3950 26K",
                        }
                        self._initialized = True
                        return True
            except Exception as exc:
                print(f"[WraithW1] init_device error: {exc}")
                self._close_hid_locked()
        return False

    def prime_status(self) -> None:
        """Send READ_STATUS (134, 0) to nudge the dongle to push a status input report."""
        try:
            self._query_cmd(_pad8(134, 0), retries=1)
        except Exception:
            pass

    def read_status_report(self) -> dict[str, Any]:
        """Return latest live status captured by the background input listener."""
        now = time.monotonic()
        needs_report = now - self._status_ts >= 10 or not self._last_status.get("battery_available")
        # Only coalesce passive requests. Slot changes always request fresh confirmation.
        if needs_report and now - self._last_status_request >= 1:
            self._last_status_request = now
            self.prime_status()
        if time.monotonic() - self._status_ts >= 10:
            return {"ok": False, "error": "HID_READ_FAILED"}
        status = dict(self._last_status)
        slot = status.get("active_dpi_slot")
        if slot is not None and slot < len(self._dpi_cache):
            status["active_dpi"] = self._dpi_cache[slot]["dpi"]
        return status

    @device_operation
    def get_battery(self):
        status = self.read_status_report()
        return self.battery_snapshot(status)

    def battery_snapshot(self, status):
        battery = {"available": bool(status.get("battery_available")),
                   "percent": status.get("battery_percent"), "charging": bool(status.get("charging"))}
        if not battery["available"] and time.monotonic() - self._status_ts < 300:
            battery["last_percent"] = self._last_status.get("battery_percent")
        return battery

    @device_read
    def read_all_dpi(self) -> list[dict[str, Any]]:
        if time.monotonic() - self._dpi_ts < 12:
            return [dict(slot) for slot in self._dpi_cache]
        slots = []
        for slot in range(4):
            resp = self._query_cmd(_pad8(140, slot))
            if resp and len(resp) >= 5:
                step = resp[3] | (resp[4] << 8)
                dpi = (step + 1) * 50
                if dpi > self._device_hw["max_dpi"]:
                    return []
            else:
                return []
            slots.append({"slot": slot, "dpi": dpi})
        self._dpi_cache = slots
        self._dpi_ts = time.monotonic()
        return [dict(slot) for slot in slots]

    @device_read
    def read_polling_rate(self) -> int | None:
        resp = self._query_cmd(_pad8(141, 0))
        if resp and len(resp) >= 3:
            return CODE_TO_POLLING.get(resp[2])
        return None

    @device_read
    def read_sensor_setting(self, sub: int) -> int | None:
        resp = self._query_cmd(_pad8(138, sub))
        if resp and len(resp) >= 4:
            return resp[3]
        return None

    @device_read
    def read_profile_setting(self, sub: int) -> int | None:
        resp = self._query_cmd(_pad8(137, sub))
        if resp and len(resp) >= 5:
            if sub == 3:
                return resp[3] | (resp[4] << 8)
            return resp[3]
        return None

    # --- Hardware Write Commands ---
    @device_operation
    def set_dpi(self, slot: int, dpi: int) -> dict[str, Any]:
        if type(slot) is not int or slot not in range(4):
            return {"ok": False, "error": "INVALID_SLOT"}
        if type(dpi) is not int or dpi % 50 or not 50 <= dpi <= self._device_hw["max_dpi"]:
            return {"ok": False, "error": "UNSUPPORTED_DPI"}
        step = dpi // 50 - 1
        self._dpi_ts = float("-inf")
        self._send_cmd(_pad8(12, slot, step & 255, step >> 8))
        def matches():
            reply = self._query_cmd(_pad8(140, slot))
            return (reply and len(reply) >= 5 and reply[2] == slot
                    and (reply[3] | reply[4] << 8) == step)

        if not self._confirm(matches):
            return {"ok": False, "error": "DPI_NOT_CONFIRMED"}
        if slot < len(self._dpi_cache):
            self._dpi_cache[slot] = {"slot": slot, "dpi": dpi}
        return {"ok": True, "slot": slot, "dpi": dpi}

    @staticmethod
    def _confirm(matches):
        # A W1 wireless receiver can return no report for ~200 ms after a write.
        # Never replay the write. Bound retries and accept only the requested value.
        return confirm_readback(matches, (0.025, 0.060, 0.105, 0.160))

    @device_operation
    def switch_dpi_slot(self, slot: int) -> dict[str, Any]:
        if type(slot) is not int or slot not in range(4):
            return {"ok": False, "error": "INVALID_SLOT"}
        before = time.monotonic()
        self._send_cmd(_pad8(11, 4, slot))
        self.prime_status()
        for _ in range(55):
            if self._status_ts >= before and self._last_status.get("active_dpi_slot") == slot:
                return {"ok": True, "active_dpi_slot": slot}
            time.sleep(0.01)
        return {"ok": False, "error": "SLOT_NOT_CONFIRMED"}

    @device_operation
    def set_polling_rate(self, hz: int) -> dict[str, Any]:
        if type(hz) is not int or hz not in self.polling_rates:
            return {"ok": False, "error": "UNSUPPORTED_POLLING_RATE"}
        self._send_cmd(_pad8(13, POLLING_TO_CODE[hz]))
        if not self._confirm(lambda: self.read_polling_rate() == hz):
            return {"ok": False, "error": "POLLING_NOT_CONFIRMED"}
        return {"ok": True, "polling_hz": hz}

    def _set_sensor(self, key, sub, value, code):
        self._send_cmd(_pad8(10, sub, code))
        if not self._confirm(lambda: self.read_sensor_setting(sub) == code):
            return {"ok": False, "error": "SENSOR_NOT_CONFIRMED"}
        return {"ok": True, key: value}

    @device_operation
    def set_lod(self, lod_mm: float) -> dict[str, Any]:
        if type(lod_mm) not in (int, float) or lod_mm not in LOD_TO_CODE:
            return {"ok": False, "error": "INVALID_LOD"}
        return self._set_sensor("lod_mm", 1, lod_mm, LOD_TO_CODE[lod_mm])

    @device_operation
    def set_ripple(self, enabled: bool) -> dict[str, Any]:
        return self._set_sensor("ripple", 2, bool(enabled), int(bool(enabled)))

    @device_operation
    def set_angle_snap(self, enabled: bool) -> dict[str, Any]:
        return self._set_sensor("angle_snap", 3, bool(enabled), int(bool(enabled)))

    @device_operation
    def set_motion_sync(self, enabled: bool) -> dict[str, Any]:
        return self._set_sensor("motion_sync", 4, bool(enabled), int(bool(enabled)))

    @device_operation
    def set_debounce(self, ms: int) -> dict[str, Any]:
        if type(ms) is not int or not 0 <= ms <= 30:
            return {"ok": False, "error": "INVALID_DEBOUNCE"}
        self._send_cmd(_pad8(9, 1, ms))
        if not self._confirm(lambda: self.read_profile_setting(1) == ms):
            return {"ok": False, "error": "SENSOR_NOT_CONFIRMED"}
        return {"ok": True, "debounce": ms}

    @device_operation
    def set_sleep_timer(self, seconds: int) -> dict[str, Any]:
        if type(seconds) is not int or not 10 <= seconds <= 900:
            return {"ok": False, "error": "INVALID_SLEEP"}
        self._send_cmd(_pad8(9, 3, seconds & 255, seconds >> 8))
        if not self._confirm(lambda: self.read_profile_setting(3) == seconds):
            return {"ok": False, "error": "SENSOR_NOT_CONFIRMED"}
        return {"ok": True, "sleep_timer": seconds}

    @device_operation
    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        val = set_windows_pointer_speed(speed)
        return {"ok": True, "pointer_speed": val}

    @device_operation
    def set_enhance_precision(self, enabled: bool) -> dict[str, Any]:
        val = set_windows_enhance_precision(enabled)
        return {"ok": True, "enhance_precision": val}

    def cached_polling_rates(self):
        """None means the rate list still requires a device query."""
        return self.polling_rates if self._initialized else None

    @property
    def polling_rates(self):
        return sorted(hz for hz in POLLING_TO_CODE if hz <= 1000 or self._device_hw["is_8k"])

    def get_info(self) -> DeviceInfo:
        return DeviceInfo(
            id="wraith-w1",
            name="Wraith W1 Freestyle",
            brand="Wraith / PixArt",
            category="mouse",
            vendor_id=PIXART_VID,
            product_id=self.product_id,
            connected=True,
            capabilities=list(support.W1),
            extra={"dongle": "PixArt 8K Wireless", "web_driver": "https://www.w1.software/"},
        )

    @device_operation
    def get_state(self) -> dict[str, Any]:
        if not self.init_device():
            return {"ok": False, "error": "HID_READ_FAILED"}
        dpi_slots = self.read_all_dpi()
        polling_hz = self.read_polling_rate()
        lod_code = self.read_sensor_setting(1)
        ripple = self.read_sensor_setting(2)
        angle_snap = self.read_sensor_setting(3)
        motion_sync = self.read_sensor_setting(4)
        debounce = self.read_profile_setting(1)
        sleep_timer = self.read_profile_setting(3)
        status = self.read_status_report()
        for reading in (dpi_slots, polling_hz, lod_code, ripple, angle_snap, motion_sync, debounce, sleep_timer):
            if isinstance(reading, dict):
                return reading

        win_cfg = get_windows_mouse_settings()
        result = {
            "capabilities": self.get_info().capabilities,
            "id": "wraith-w1",
            "connected": True,
            "hw": self._device_hw,
            "battery": self.battery_snapshot(status),
            "dpi_slots": dpi_slots,
            # This setting changes only on stage selection. Do not invent stage 1
            # when the battery sample expires or before the first input report.
            "active_dpi_slot": self._last_status.get("active_dpi_slot"),
            "polling_hz": polling_hz or status.get("polling_hz") or 1000,
            "lod_mm": CODE_TO_LOD.get(lod_code, status.get("lod_mm", 1)),
            "ripple": (ripple == 1) if ripple is not None else bool(status.get("ripple", False)),
            "angle_snap": (angle_snap == 1) if angle_snap is not None else bool(status.get("angle_snap", False)),
            "motion_sync": (motion_sync == 1) if motion_sync is not None else bool(status.get("motion_sync", True)),
            "debounce": debounce if debounce is not None else status.get("debounce", 2),
            "sleep_timer": sleep_timer if sleep_timer is not None else 300,
            "pointer_speed": win_cfg["pointer_speed"],
            "enhance_precision": win_cfg["enhance_precision"],
        }
        result["polling_rates"] = self.polling_rates
        return result

    @classmethod
    def detect(cls, interfaces=None) -> WraithW1 | None:
        for d in (hid.enumerate(PIXART_VID) if interfaces is None else interfaces):
            if d["vendor_id"] != PIXART_VID:
                continue
            if d["product_id"] in WRAITH_W1_PIDS and d["usage_page"] == W1_USAGE_PAGE:
                return cls(
                    hid_path=d["path"],
                    product_id=d["product_id"],
                    product_name=d.get("product_string") or "Wraith W1 Freestyle",
                )
        return None
