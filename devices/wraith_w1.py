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

import ctypes
import threading
import time
from typing import Any

import hid

from core.device_base import BaseDevice, DeviceInfo, device_operation, device_read, require_write

PIXART_VID = 0x093A
WRAITH_W1_PIDS = (0x522C, 0x622C)  # Wireless 8K dongle, Wired
W1_USAGE_PAGE = 0xFF05
REPORT_ID = 0x09

POLLING_TO_CODE = {1000: 0, 500: 1, 250: 2, 125: 3, 8000: 4, 4000: 5, 2000: 6}
CODE_TO_POLLING = {v: k for k, v in POLLING_TO_CODE.items()}

LOD_TO_CODE = {1: 0, 2: 1, 0.7: 2}
CODE_TO_LOD = {0: 1, 1: 2, 2: 0.7}

SPI_GETMOUSESPEED = 0x0070
SPI_SETMOUSESPEED = 0x0071
SPI_GETMOUSE = 0x0003
SPI_SETMOUSE = 0x0004
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02


def _get_windows_mouse_settings() -> dict[str, Any]:
    user32 = ctypes.windll.user32
    speed = ctypes.c_int(10)
    if not user32.SystemParametersInfoW(SPI_GETMOUSESPEED, 0, ctypes.byref(speed), 0):
        raise OSError("SPI_FAILED")
    params = (ctypes.c_int * 3)()
    if not user32.SystemParametersInfoW(SPI_GETMOUSE, 0, ctypes.byref(params), 0):
        raise OSError("SPI_FAILED")
    return {
        "pointer_speed": speed.value,
        "enhance_precision": bool(params[2]),
    }


def _set_windows_pointer_speed(speed: int) -> int:
    clamped = max(1, min(20, int(speed)))
    if not ctypes.windll.user32.SystemParametersInfoW(
        SPI_SETMOUSESPEED, 0, clamped, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
    ):
        raise OSError("SPI_FAILED")
    return clamped


def _set_windows_enhance_precision(enabled: bool) -> bool:
    user32 = ctypes.windll.user32
    params = (ctypes.c_int * 3)()
    if not user32.SystemParametersInfoW(SPI_GETMOUSE, 0, ctypes.byref(params), 0):
        raise OSError("SPI_FAILED")
    params[2] = 1 if enabled else 0
    if not user32.SystemParametersInfoW(
        SPI_SETMOUSE, 0, ctypes.byref(params), SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
    ):
        raise OSError("SPI_FAILED")
    return bool(enabled)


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
                        self._parse_input_report(pkt)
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
        battery_pct = min(data[0] & 0x7F, 100)
        polling_code = data[1] & 0x0F
        dpi_slot = (data[1] >> 4) & 0x0F
        debounce = data[2] & 0x3F
        dpi_step = data[4]
        lod_code = (data[6] >> 4) & 0x0F

        parsed = {
            "battery_available": battery_pct > 0 or charging,
            "battery_percent": battery_pct if (battery_pct > 0 or charging) else None,
            "charging": charging,
            "active_dpi_slot": dpi_slot,
            "active_dpi": (dpi_step + 1) * 50,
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
                        if resp[1] == cmd and not (resp[1] == 0 and resp[2] == 0 and resp[3] == 0):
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
        if time.monotonic() - self._status_ts >= 10 or not self._last_status.get("battery_available"):
            self.prime_status()
        if time.monotonic() - self._status_ts >= 10:
            return {"ok": False, "error": "HID_READ_FAILED"}
        return dict(self._last_status)

    @device_operation
    def get_battery(self):
        status = self.read_status_report()
        return {"available": bool(status.get("battery_available")), "percent": status.get("battery_percent"),
                "charging": bool(status.get("charging"))}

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
        slot = max(0, min(3, int(slot)))
        max_dpi = int(self._device_hw.get("max_dpi", 30000))
        clamped = max(50, min(max_dpi, round(int(dpi) / 50) * 50))
        step = (clamped // 50) - 1
        payload = [12, slot, step & 0xFF, (step >> 8) & 0xFF, 0, 0, 0, 0]
        self._send_cmd(payload)
        self._dpi_ts = float("-inf")
        return {"ok": True, "slot": slot, "dpi": clamped}

    @device_operation
    def switch_dpi_slot(self, slot: int) -> dict[str, Any]:
        slot = max(0, min(3, int(slot)))
        self._send_cmd(_pad8(11, 4, slot))
        return {"ok": True, "active_dpi_slot": slot}

    @device_operation
    def set_polling_rate(self, hz: int) -> dict[str, Any]:
        hz = int(hz)
        if hz not in self.polling_rates:
            return {"ok": False, "error": f"Geçersiz polling rate: {hz}"}
        self._send_cmd(_pad8(13, POLLING_TO_CODE[hz]))
        return {"ok": True, "polling_hz": hz}

    @device_operation
    def set_lod(self, lod_mm: float) -> dict[str, Any]:
        lod_val = float(lod_mm)
        if lod_val not in LOD_TO_CODE:
            return {"ok": False, "error": f"Geçersiz LOD: {lod_mm}"}
        self._send_cmd(_pad8(10, 1, LOD_TO_CODE[lod_val]))
        return {"ok": True, "lod_mm": lod_val}

    @device_operation
    def set_ripple(self, enabled: bool) -> dict[str, Any]:
        self._send_cmd(_pad8(10, 2, 1 if enabled else 0))
        return {"ok": True, "ripple": bool(enabled)}

    @device_operation
    def set_angle_snap(self, enabled: bool) -> dict[str, Any]:
        self._send_cmd(_pad8(10, 3, 1 if enabled else 0))
        return {"ok": True, "angle_snap": bool(enabled)}

    @device_operation
    def set_motion_sync(self, enabled: bool) -> dict[str, Any]:
        self._send_cmd(_pad8(10, 4, 1 if enabled else 0))
        return {"ok": True, "motion_sync": bool(enabled)}

    @device_operation
    def set_debounce(self, ms: int) -> dict[str, Any]:
        clamped = max(0, min(30, int(ms)))
        self._send_cmd(_pad8(9, 1, clamped))
        return {"ok": True, "debounce": clamped}

    @device_operation
    def set_sleep_timer(self, seconds: int) -> dict[str, Any]:
        clamped = max(10, min(900, int(seconds)))
        self._send_cmd(_pad8(9, 3, clamped & 0xFF, (clamped >> 8) & 0xFF))
        return {"ok": True, "sleep_timer": clamped}

    @device_operation
    def set_pointer_speed(self, speed: int) -> dict[str, Any]:
        val = _set_windows_pointer_speed(speed)
        return {"ok": True, "pointer_speed": val}

    @device_operation
    def set_enhance_precision(self, enabled: bool) -> dict[str, Any]:
        val = _set_windows_enhance_precision(enabled)
        return {"ok": True, "enhance_precision": val}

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
            capabilities=["battery", "dpi", "polling_rate", "lod", "dpi_slot", "debounce", "pointer_speed",
                          "enhance_precision", "sleep", "motion_sync", "ripple", "angle_snap"],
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

        win_cfg = _get_windows_mouse_settings()
        result = {
            "capabilities": self.get_info().capabilities,
            "id": "wraith-w1",
            "connected": True,
            "hw": self._device_hw,
            "battery": {
                "available": bool(status.get("battery_available")),
                "percent": status.get("battery_percent"),
                "charging": bool(status.get("charging")),
            },
            "dpi_slots": dpi_slots,
            "active_dpi_slot": status.get("active_dpi_slot", 0),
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
