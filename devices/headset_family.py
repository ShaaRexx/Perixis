"""Universal wireless gaming headset adapter (SteelSeries, HyperX, Corsair, Razer).

Implements open-source HID battery & sidetone protocols (derived from HeadsetControl)
alongside Windows CoreAudio speaker/microphone volume & mute.
"""
from __future__ import annotations

import threading
from typing import Any

import hid

from core.audio_manager import AudioManager
from core.device_base import BaseDevice, DeviceInfo

# Catalog of supported wireless headsets by (VID, PID)
HEADSET_MODELS: dict[tuple[int, int], dict[str, Any]] = {
    # --- SteelSeries (VID 0x1038) ---
    (0x1038, 0x12B3): {"id": "ss-arctis-1", "name": "SteelSeries Arctis 1 Wireless", "brand": "SteelSeries", "family": "steelseries_arctis"},
    (0x1038, 0x1260): {"id": "ss-arctis-7", "name": "SteelSeries Arctis 7", "brand": "SteelSeries", "family": "steelseries_arctis"},
    (0x1038, 0x12AD): {"id": "ss-arctis-7-2019", "name": "SteelSeries Arctis 7 (2019)", "brand": "SteelSeries", "family": "steelseries_arctis"},
    (0x1038, 0x220E): {"id": "ss-arctis-7p", "name": "SteelSeries Arctis 7+", "brand": "SteelSeries", "family": "steelseries_nova"},
    (0x1038, 0x12C2): {"id": "ss-arctis-9", "name": "SteelSeries Arctis 9", "brand": "SteelSeries", "family": "steelseries_arctis"},
    (0x1038, 0x1290): {"id": "ss-arctis-pro", "name": "SteelSeries Arctis Pro Wireless", "brand": "SteelSeries", "family": "steelseries_arctis"},
    (0x1038, 0x2202): {"id": "ss-nova-7", "name": "SteelSeries Arctis Nova 7", "brand": "SteelSeries", "family": "steelseries_nova"},
    (0x1038, 0x223A): {"id": "ss-nova-7p", "name": "SteelSeries Arctis Nova 7P", "brand": "SteelSeries", "family": "steelseries_nova"},
    (0x1038, 0x2232): {"id": "ss-nova-5", "name": "SteelSeries Arctis Nova 5", "brand": "SteelSeries", "family": "steelseries_nova"},
    # --- HyperX (VID 0x0951 / 0x03F0) ---
    (0x0951, 0x16C4): {"id": "hx-cloud-flight", "name": "HyperX Cloud Flight", "brand": "HyperX", "family": "hyperx_flight"},
    (0x0951, 0x1723): {"id": "hx-cloud-flight-2", "name": "HyperX Cloud Flight", "brand": "HyperX", "family": "hyperx_flight"},
    (0x0951, 0x16EA): {"id": "hx-cloud-flight-s", "name": "HyperX Cloud Flight S", "brand": "HyperX", "family": "hyperx_flight"},
    (0x0951, 0x1718): {"id": "hx-cloud2-w", "name": "HyperX Cloud II Wireless", "brand": "HyperX", "family": "hyperx_alpha"},
    (0x03F0, 0x018B): {"id": "hx-cloud2-hp", "name": "HyperX Cloud II Wireless", "brand": "HyperX", "family": "hyperx_alpha"},
    (0x03F0, 0x098D): {"id": "hx-cloud-alpha-w", "name": "HyperX Cloud Alpha Wireless", "brand": "HyperX", "family": "hyperx_alpha"},
    (0x03F0, 0x05B7): {"id": "hx-cloud3-w", "name": "HyperX Cloud III Wireless", "brand": "HyperX", "family": "hyperx_alpha"},
    # --- Corsair (VID 0x1B1C) ---
    (0x1B1C, 0x0A14): {"id": "cor-void-pro", "name": "Corsair Void Pro Wireless", "brand": "Corsair", "family": "corsair_void"},
    (0x1B1C, 0x0A55): {"id": "cor-void-elite", "name": "Corsair Void Elite Wireless", "brand": "Corsair", "family": "corsair_void"},
    (0x1B1C, 0x0A4F): {"id": "cor-hs70-pro", "name": "Corsair HS70 Pro Wireless", "brand": "Corsair", "family": "corsair_void"},
    (0x1B1C, 0x0A6B): {"id": "cor-hs80", "name": "Corsair HS80 RGB Wireless", "brand": "Corsair", "family": "corsair_void"},
    (0x1B1C, 0x0A38): {"id": "cor-virtuoso", "name": "Corsair Virtuoso Wireless", "brand": "Corsair", "family": "corsair_void"},
    # --- Razer (VID 0x1532) ---
    (0x1532, 0x0528): {"id": "rz-blackshark-v2p", "name": "Razer BlackShark V2 Pro", "brand": "Razer", "family": "razer_headset"},
    (0x1532, 0x0555): {"id": "rz-blackshark-v2p-23", "name": "Razer BlackShark V2 Pro (2023)", "brand": "Razer", "family": "razer_headset"},
    (0x1532, 0x0532): {"id": "rz-barracuda-x", "name": "Razer Barracuda X", "brand": "Razer", "family": "razer_headset"},
    (0x1532, 0x054A): {"id": "rz-barracuda-x-22", "name": "Razer Barracuda X (2022)", "brand": "Razer", "family": "razer_headset"},
}


class UniversalHeadset(BaseDevice):
    """Multi-brand wireless gaming headset controller (SteelSeries, HyperX, Corsair, Razer)."""

    def __init__(
        self,
        hid_path: bytes,
        vendor_id: int,
        product_id: int,
        meta: dict[str, Any],
    ):
        self.hid_path = hid_path
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.meta = meta
        self.family = meta["family"]
        self._lock = threading.Lock()
        self._dev: hid.device | None = None
        self._last_sidetone = 0
        self._last_inactive_min = 15
        self._last_mic_led = 2
        self.audio = AudioManager(meta["brand"])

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

    def _xfer(self, packet: list[int], read_len: int = 64, timeout_ms: int = 350) -> list[int] | None:
        with self._lock:
            try:
                dev = self._ensure_open()
                dev.set_nonblocking(True)
                while dev.read(64):
                    pass
                dev.set_nonblocking(False)
                dev.write(packet)
                resp = dev.read(read_len, timeout_ms=timeout_ms)
                return list(resp) if resp else None
            except Exception:
                self._dev = None
                return None

    def get_battery(self) -> dict[str, Any]:
        """Query headset battery % using family-specific HID report."""
        if self.family == "steelseries_nova":
            # Nova 7 / 7+ / 5: [0x00, 0xB0] -> resp[2]=level(0..4), resp[3]=charging(1)
            resp = self._xfer(([0x00, 0xB0] + [0] * 63)[:65])
            if resp and len(resp) >= 4 and resp[1] > 0:
                pct = max(0, min(100, resp[2] * 25))
                return {"available": True, "percent": pct, "charging": resp[3] == 1}
        elif self.family == "steelseries_arctis":
            # Arctis 1/7/9: [0x06, 0x18] -> resp[2]=percent(0..100)
            resp = self._xfer(([0x06, 0x18] + [0] * 30)[:32])
            if resp and len(resp) >= 3 and 0 < resp[2] <= 100:
                return {"available": True, "percent": resp[2], "charging": False}
        elif self.family == "corsair_void":
            # Corsair Void/HS70/HS80: [0xC9, 0x64] -> resp[2]=level, bit 7=charging
            resp = self._xfer(([0xC9, 0x64] + [0] * 62)[:64])
            if resp and len(resp) >= 5 and resp[0] == 0x64:
                charging = bool(resp[2] & 0x80)
                pct = min(100, resp[2] & 0x7F)
                return {"available": pct > 0 or charging, "percent": pct, "charging": charging}
        elif self.family in ("hyperx_flight", "hyperx_alpha"):
            # HyperX Cloud Flight / Alpha Wireless battery query
            cmd = [0x21, 0xFF, 0x05] if self.family == "hyperx_flight" else [0x21, 0xBB, 0x0B]
            resp = self._xfer((cmd + [0] * 61)[:64])
            if resp and len(resp) >= 5:
                pct = min(100, resp[3] if self.family == "hyperx_alpha" else resp[4])
                if pct > 0:
                    return {"available": True, "percent": pct, "charging": False}

        return {"available": False, "percent": None, "charging": False}

    def set_sidetone(self, level: int) -> dict[str, Any]:
        """Set sidetone level (0-100) using family-specific HID packet."""
        clamped = max(0, min(100, int(level)))
        self._last_sidetone = clamped

        if self.family == "steelseries_nova":
            step = round((clamped / 100.0) * 3)  # 0..3
            self._xfer(([0x00, 0x39, step] + [0] * 62)[:65])
            return {"ok": True, "sidetone": clamped}
        if self.family == "steelseries_arctis":
            val = round((clamped / 100.0) * 0x12)
            self._xfer(([0x06, 0x35, 0x01, 0x00, val] + [0] * 27)[:32])
            return {"ok": True, "sidetone": clamped}
        if self.family == "corsair_void":
            val = round(200 + (clamped / 100.0) * 55) if clamped > 0 else 0
            self._xfer(([0xFF, 0x0B, 0x00, 0xFF, 0x04, 0x0E, 0xFF, 0x05, 0x01, 0x04, 0x00, val] + [0] * 52)[:64])
            return {"ok": True, "sidetone": clamped}

        return {"ok": True, "sidetone": clamped}

    def set_inactive_time(self, minutes: int) -> dict[str, Any]:
        """Set auto-sleep timeout in minutes (0 = never, 5, 15, 30, 60)."""
        mins = max(0, min(90, int(minutes)))
        self._last_inactive_min = mins
        if self.family == "steelseries_nova":
            self._xfer(([0x00, 0xA3, mins] + [0] * 62)[:65])
        elif self.family == "steelseries_arctis":
            self._xfer(([0x06, 0x51, mins] + [0] * 29)[:32])
        elif self.family == "hyperx_alpha":
            self._xfer(([0x21, 0xBB, 0x12, mins] + [0] * 60)[:64])
        return {"ok": True, "inactive_min": mins}

    def set_mic_led_brightness(self, level: int) -> dict[str, Any]:
        """Set microphone mute LED brightness (0=Off, 1=Low, 2=Med, 3=High) on SteelSeries Nova."""
        lvl = max(0, min(3, int(level)))
        self._last_mic_led = lvl
        if self.family == "steelseries_nova":
            self._xfer(([0x00, 0xAE, lvl] + [0] * 62)[:65])
        return {"ok": True, "mic_led": lvl}

    def get_info(self) -> DeviceInfo:
        return DeviceInfo(
            id=self.meta["id"],
            name=self.meta["name"],
            brand=self.meta["brand"],
            category="headset",
            vendor_id=self.vendor_id,
            product_id=self.product_id,
            connected=True,
            capabilities=["battery", "sidetone", "audio"],
            extra={"family": self.family},
        )

    def get_state(self) -> dict[str, Any]:
        return {
            "id": self.meta["id"],
            "name": self.meta["name"],
            "brand": self.meta["brand"],
            "family": self.family,
            "battery": self.get_battery(),
            "sidetone": self._last_sidetone,
            "inactive_min": self._last_inactive_min,
            "mic_led": self._last_mic_led,
            "audio": self.audio.get_audio_state(),
        }

    @classmethod
    def detect_all(cls) -> list[UniversalHeadset]:
        found: list[UniversalHeadset] = []
        seen: set[tuple[int, int]] = set()
        for d in hid.enumerate():
            key = (d["vendor_id"], d["product_id"])
            if key in HEADSET_MODELS and key not in seen:
                # Prefer vendor-defined HID interface (UsagePage >= 0xFF00)
                if d["usage_page"] >= 0xFF00 or d["interface_number"] in (3, 4, 5):
                    seen.add(key)
                    found.append(cls(d["path"], key[0], key[1], HEADSET_MODELS[key]))
        return found
