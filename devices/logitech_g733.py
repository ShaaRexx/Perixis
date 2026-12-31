"""Logitech G733 Gaming Headset HID++ 2.0 adapter.

Supports:
- Dynamic HID++ 2.0 feature discovery (Root 0x0000)
- Battery voltage & percentage + charging state (ADC Measurement 0x1F20 / Unified Battery 0x1004)
- Sidetone level (0-100%) (Feature 0x8300)
- Dual-zone LIGHTSYNC RGB control: Off / Fixed / Breathing / Cycle (Feature 0x8070)
- Windows speaker & microphone volume/mute via AudioManager
"""
from __future__ import annotations

import threading
from typing import Any

import hid

from core.audio_manager import AudioManager
from core.device_base import BaseDevice, DeviceInfo, device_operation, device_read, drain_reports, require_write

LOGITECH_VID = 0x046D
G733_PIDS = (0x0AB5, 0x0AFE, 0x0B1F)
HIDPP_USAGE_PAGE = 0xFF43
HIDPP_USAGE = 0x0202

# HID++ 2.0 Feature IDs
FEAT_ROOT = 0x0000
FEAT_FEATURE_SET = 0x0001
FEAT_UNIFIED_BATTERY = 0x1004
FEAT_ADC_MEASUREMENT = 0x1F20
FEAT_COLOR_LED_EFFECTS = 0x8070
FEAT_EQUALIZER = 0x8310
FEAT_SIDETONE = 0x8300

# G733 Li-ion discharge curve (millivolts -> percentage), derived from HeadsetControl
G733_VOLTAGE_TABLE = [
    (4186, 100),
    (4067, 90),
    (3989, 80),
    (3922, 70),
    (3859, 60),
    (3811, 50),
    (3778, 40),
    (3751, 30),
    (3717, 20),
    (3671, 10),
    (3646, 5),
    (3500, 0),
]


def voltage_to_percent(mv: int) -> int:
    if mv >= G733_VOLTAGE_TABLE[0][0]:
        return 100
    if mv <= G733_VOLTAGE_TABLE[-1][0]:
        return 0
    for i in range(len(G733_VOLTAGE_TABLE) - 1):
        v_hi, p_hi = G733_VOLTAGE_TABLE[i]
        v_lo, p_lo = G733_VOLTAGE_TABLE[i + 1]
        if v_lo <= mv <= v_hi:
            ratio = (mv - v_lo) / (v_hi - v_lo)
            return round(p_lo + ratio * (p_hi - p_lo))
    return 0


class LogitechG733(BaseDevice):
    """HID++ 2.0 controller for Logitech G733 LIGHTSPEED Wireless Headset."""

    def __init__(self, hid_path: bytes, product_id: int = 0x0AB5):
        if product_id not in G733_PIDS:
            raise ValueError("G733_PID")
        self.hid_path = hid_path
        self.product_id = product_id
        self._lock = threading.Lock()
        self._dev: hid.device | None = None
        self._feature_cache: dict[int, int] = {}
        self._sw_id = 0x0A
        self.audio = AudioManager("G733", vendor_id=LOGITECH_VID, product_id=product_id)
        # Track last known UI state for RGB & sidetone
        self._last_rgb: dict[int, dict[str, Any]] = {
            0: {"mode": "fixed", "color": "#00e5ff", "brightness": 100, "speed": 2000},
            1: {"mode": "fixed", "color": "#7c3aed", "brightness": 100, "speed": 2000},
        }
        self._last_sidetone: int = 0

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

    def _hidpp_request(
        self,
        feature_idx: int,
        function_id: int,
        params: list[int] | None = None,
        timeout_ms: int = 600,
    ) -> list[int] | None:
        """Send a 20-byte HID++ 2.0 long report and wait for matching response."""
        params = params or []
        func_sw = ((function_id & 0x0F) << 4) | (self._sw_id & 0x0F)
        packet = [0x11, 0xFF, feature_idx & 0xFF, func_sw] + list(params)
        packet = (packet + [0x00] * 20)[:20]

        try:
            return self._exchange(packet, timeout_ms)
        except (OSError, ValueError):
            self.close()
            return None

    def _exchange(self, packet, timeout_ms):
        with self._lock:
            dev = self._ensure_open()
            # Drain any stale input reports
            drain_reports(dev, 64)

            require_write(dev.write(packet), len(packet))

            # Wait for matching response (up to 6 reads in case of unrelated notifications)
            for _ in range(6):
                resp = dev.read(64, timeout_ms=timeout_ms)
                if not resp:
                    return None
                # HID++ error frame: [0x11, 0xFF, 0xFF, feature_idx, func_sw, error_code, ...]
                if len(resp) >= 6 and resp[0] == 0x11 and resp[2] == 0xFF:
                    return None
                if len(resp) >= 4 and resp[0] == 0x11 and resp[1:4] == packet[1:4]:
                    return list(resp)
            return None

    def get_feature_index(self, feature_id: int) -> int | None:
        if feature_id in self._feature_cache:
            return self._feature_cache[feature_id]
        hi = (feature_id >> 8) & 0xFF
        lo = feature_id & 0xFF
        resp = self._hidpp_request(0x00, 0x00, [hi, lo, 0x00])
        if resp and len(resp) >= 5 and resp[4] != 0x00:
            self._feature_cache[feature_id] = resp[4]
            return resp[4]
        return None

    @device_read
    def discover_features(self) -> list[dict[str, Any]]:
        """Enumerate all HID++ 2.0 features advertised by the headset."""
        fset_idx = self.get_feature_index(FEAT_FEATURE_SET)
        if fset_idx is None:
            return []
        count_resp = self._hidpp_request(fset_idx, 0x00)
        if not count_resp or len(count_resp) < 5:
            return []
        count = count_resp[4]
        features = []
        for idx in range(count):
            resp = self._hidpp_request(fset_idx, 0x01, [idx])
            if resp and len(resp) >= 7:
                fid = (resp[4] << 8) | resp[5]
                ftype = resp[6]
                features.append({"index": idx, "feature_id": f"0x{fid:04X}", "type": ftype})
        return features

    @device_operation
    def get_battery(self) -> dict[str, Any]:
        """Read battery percentage, millivolts, and charging state."""
        # Try ADC Measurement (0x1F20) — standard on G733
        adc_idx = self.get_feature_index(FEAT_ADC_MEASUREMENT)
        if adc_idx is not None:
            resp = self._hidpp_request(adc_idx, 0x00)
            if resp and len(resp) >= 7:
                mv = (resp[4] << 8) | resp[5]
                status_byte = resp[6]
                # 0x01 = discharging, 0x03 = charging, 0x00 = off
                charging = status_byte == 0x03
                if mv == 0:
                    return {"available": False, "charging": False, "percent": None, "voltage_mv": 0}
                return {
                    "available": True,
                    "percent": voltage_to_percent(mv),
                    "voltage_mv": mv,
                    "charging": charging,
                    "raw_status": status_byte,
                }

        # Fallback: Unified Battery (0x1004)
        ub_idx = self.get_feature_index(FEAT_UNIFIED_BATTERY)
        if ub_idx is not None:
            resp = self._hidpp_request(ub_idx, 0x01)
            if resp and len(resp) >= 7:
                return {
                    "available": True,
                    "percent": resp[4],
                    "charging": resp[6] in (1, 2, 3),
                    "raw_status": resp[6],
                }

        return {"available": False, "percent": None, "charging": False}

    @device_read
    def get_sidetone(self) -> int | None:
        st_idx = self.get_feature_index(FEAT_SIDETONE)
        if st_idx is None:
            return None
        resp = self._hidpp_request(st_idx, 0x00)
        if resp and len(resp) >= 5:
            self._last_sidetone = resp[4]
            return resp[4]
        return None

    @device_operation
    def set_sidetone(self, level: int) -> dict[str, Any]:
        """Set sidetone level from 0 to 100."""
        clamped = max(0, min(100, int(level)))
        st_idx = self.get_feature_index(FEAT_SIDETONE)
        if st_idx is None:
            return {"ok": False, "error": "Sidetone feature not found (is headset powered on?)"}
        resp = self._hidpp_request(st_idx, 0x01, [clamped])
        if not resp:
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._last_sidetone = clamped
        return {"ok": bool(resp), "sidetone": clamped}

    @device_operation
    def set_rgb_zone(
        self,
        zone: int,
        mode: str = "fixed",
        color_hex: str = "#00e5ff",
        brightness: int = 100,
        speed_ms: int = 2000,
    ) -> dict[str, Any]:
        """Set RGB effect on G733 zone (0 = top/logo, 1 = bottom/strip).

        HID++ 0x8070 (COLOR LED EFFECTS) setZoneEffect (func 0x03):
        [zone, effect_type, R, G, B, p1, p2, p3, p4, p5, ...]
        effect_type: 0x00=Off, 0x01=Fixed, 0x02=Cycle, 0x03=Breathing
        """
        led_idx = self.get_feature_index(FEAT_COLOR_LED_EFFECTS)
        if led_idx is None:
            return {"ok": False, "error": "RGB feature (0x8070) not found (is headset powered on?)"}

        zone = 1 if int(zone) == 1 else 0
        hex_clean = color_hex.lstrip("#")
        if len(hex_clean) != 6:
            hex_clean = "00e5ff"
        r = int(hex_clean[0:2], 16)
        g = int(hex_clean[2:4], 16)
        b = int(hex_clean[4:6], 16)
        bright = max(1, min(100, int(brightness)))
        speed = max(500, min(20000, int(speed_ms)))
        sp_hi = (speed >> 8) & 0xFF
        sp_lo = speed & 0xFF

        if mode == "off":
            params = [zone, 0x00, 0, 0, 0, 0, 0, 0, 0, 0]
        elif mode == "cycle":
            # [zone, 0x02, 0, 0, 0, 0, 0, sp_hi, sp_lo, bright]
            params = [zone, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, sp_hi, sp_lo, bright]
        elif mode == "breathing":
            # [zone, 0x03, R, G, B, sp_hi, sp_lo, 0x00, bright]
            params = [zone, 0x03, r, g, b, sp_hi, sp_lo, 0x00, bright, 0x00]
        else:
            # Fixed color: apply brightness scaling
            scale = bright / 100.0
            params = [zone, 0x01, round(r * scale), round(g * scale), round(b * scale), 0, 0, 0, 0, 0]

        # Some G733 firmwares use func 0x03 (setZoneEffect) on 0x8070
        resp = self._hidpp_request(led_idx, 0x03, params)
        if not resp:
            return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._last_rgb[zone] = {
            "mode": mode,
            "color": f"#{hex_clean}",
            "brightness": bright,
            "speed": speed,
        }
        return {"ok": bool(resp), "zone": zone, **self._last_rgb[zone]}

    @device_operation
    def get_eq_info(self) -> dict[str, Any]:
        """Query hardware equalizer capabilities & current band gains (feature 0x8310)."""
        eq_idx = self.get_feature_index(FEAT_EQUALIZER)
        if eq_idx is None:
            return {"available": False, "bands": [], "ok": False, "error": "HID_READ_FAILED"}
        info = self._hidpp_request(eq_idx, 0x00)
        if not info or len(info) < 6:
            return {"available": False, "bands": [], "ok": False, "error": "HID_READ_FAILED"}
        num_bands = info[4]
        gain_range = info[5]  # typically 12 (+/-12 dB)
        # Read current band values (func 0x02: getEqParams)
        vals_resp = self._hidpp_request(eq_idx, 0x02, [0x00])
        gains: list[int] = []
        if vals_resp and len(vals_resp) >= 5 + num_bands:
            for b in vals_resp[5 : 5 + num_bands]:
                # Signed 8-bit integer
                gains.append(b - 256 if b > 127 else b)
        else:
            return {"available": False, "bands": [], "ok": False, "error": "HID_READ_FAILED"}
        return {
            "available": True,
            "num_bands": num_bands,
            "gain_range": gain_range,
            "gains": gains,
        }

    @device_operation
    def set_eq_bands(self, gains: list[int], save_to_ram: bool = True) -> dict[str, Any]:
        """Write hardware equalizer band gains (feature 0x8310, func 0x03)."""
        eq_idx = self.get_feature_index(FEAT_EQUALIZER)
        if eq_idx is None:
            return {"ok": False, "error": "Equalizer feature (0x8310) not found"}
        if len(gains) != 10:
            return {"ok": False, "error": "INVALID_EQ"}
        clamped = [max(-12, min(12, int(g))) for g in gains[:10]]
        encoded = [g & 0xFF for g in clamped]
        # func 0x03: [flags (0x01=RAM, 0x03=RAM+EEPROM), band0, band1, ...]
        flags = 0x01 if save_to_ram else 0x03
        resp = self._hidpp_request(eq_idx, 0x03, [flags] + encoded)
        return {"ok": bool(resp), "gains": clamped}

    @device_operation
    def apply_saved_config(self, cfg: dict[str, Any]) -> dict[str, Any]:
        """Re-apply saved RGB (both zones), sidetone, and 10-band EQ to the headset."""
        results = []
        rgb_cfg = cfg.get("rgb", {})
        for zone in (1, 0):
            z = rgb_cfg.get(str(zone)) or rgb_cfg.get(zone)
            if isinstance(z, dict):
                results.append(self.set_rgb_zone(
                    zone=zone,
                    mode=z.get("mode", "fixed"),
                    color_hex=z.get("color", "#00e5ff"),
                    brightness=int(z.get("brightness", 100)),
                    speed_ms=int(z.get("speed", 2000)),
                ))
        if "sidetone" in cfg:
            results.append(self.set_sidetone(int(cfg["sidetone"])))
        if isinstance(cfg.get("eq"), list) and len(cfg["eq"]) == 10:
            results.append(self.set_eq_bands(cfg["eq"]))
        return next((r for r in results if not r["ok"]), {"ok": True})

    def get_info(self) -> DeviceInfo:
        return DeviceInfo(
            id="logitech-g733",
            name="Logitech G733",
            brand="Logitech",
            category="headset",
            vendor_id=LOGITECH_VID,
            product_id=self.product_id,
            connected=True,
            capabilities=["battery", "rgb", "sidetone", "audio", "eq"],
        )

    @device_operation
    def get_state(self) -> dict[str, Any]:
        battery = self.get_battery()
        sidetone = self.get_sidetone()
        audio = self.audio.get_audio_state()
        eq = self.get_eq_info()
        caps = self.get_info().capabilities
        if isinstance(sidetone, dict):
            caps.remove("sidetone")
        if not eq.get("available") or len(eq.get("gains", [])) != 10:
            caps.remove("eq")
        if self.get_feature_index(FEAT_COLOR_LED_EFFECTS) is None:
            caps.remove("rgb")
        return {
            **({"ok": False, "error": "HID_READ_FAILED"} if len(caps) < 5 else {}),
            "capabilities": caps,
            "id": "logitech-g733",
            "power_on": bool(battery.get("available")),
            "battery": battery,
            "sidetone": sidetone if isinstance(sidetone, int) else self._last_sidetone,
            "rgb": {zone: dict(value) for zone, value in self._last_rgb.items()},
            "audio": audio,
            "eq": eq,
        }

    @classmethod
    def detect(cls, interfaces=None) -> LogitechG733 | None:
        for d in (hid.enumerate(LOGITECH_VID) if interfaces is None else interfaces):
            if d["vendor_id"] != LOGITECH_VID:
                continue
            if (
                d["product_id"] in G733_PIDS
                and d["usage_page"] == HIDPP_USAGE_PAGE
                and d["usage"] == HIDPP_USAGE
            ):
                return cls(hid_path=d["path"], product_id=d["product_id"])
        return None
