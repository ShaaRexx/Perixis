"""Universal wireless gaming headset adapter:
SteelSeries, HyperX, Corsair, Razer, Wraith Esports (ATK Neptune N9 / N9 V2,
ATK Mercury M1, MCHOSE V9/S9, VXE Siren V1, Wraith EVA), and ASUS ROG / TUF.

Implements open-source HID battery & sidetone protocols (derived from HeadsetControl,
Wireless-Device-Battery-Monitor / open-battery, and G-Helper) alongside Windows
CoreAudio speaker/microphone volume & mute.
"""
from __future__ import annotations

import threading
from typing import Any

import hid

from core.audio_manager import AudioManager
from core.device_base import BaseDevice, DeviceInfo, cached_battery, device_operation, drain_reports, require_write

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
    # --- Wraith Esports Wireless Headsets (ATK, MCHOSE, VXE) ---
    (0x373B, 0x1204): {"id": "atk-n9-ultra", "name": "ATK Neptune N9 Ultra", "brand": "ATK", "family": "blk_5565", "audio_hint": "ATK N9"},
    (0x291D, 0x385D): {"id": "mchose-v9-pro", "name": "MCHOSE V9 / V9 Pro Wireless", "brand": "MCHOSE", "family": "blk_5565"},
    (0x3837, 0x600A): {"id": "mchose-v9-turbo", "name": "MCHOSE V9 Turbo+ Wireless", "brand": "MCHOSE", "family": "blk_5565"},
    (0x3837, 0x6011): {"id": "mchose-v9-pro2", "name": "MCHOSE V9 Pro 2 Wireless", "brand": "MCHOSE", "family": "blk_5565"},
    (0x10D6, 0x0016): {"id": "vxe-siren-v1", "name": "VXE Siren V1 Wireless", "brand": "VXE", "family": "blk_5565"},
    # --- ASUS ROG & TUF Gaming Headsets (VID 0x0B05) ---
    (0x0B05, 0x1859): {
        "id": "asus-fusion-300",
        "name": "ASUS ROG Strix Fusion 300",
        "brand": "ASUS ROG",
        "family": "asus_fusion_300",
        "audio_hint": ["Fusion 300", "ROG Strix HS", "ROG Strix Fusion"],
        "wired": True,
        "has_lighting": False,
        "has_hw_eq": False,
        "has_hw_71": False,
    },
    (0x0B05, 0x191F): {"id": "asus-strix-go-24", "name": "ASUS ROG Strix Go 2.4", "brand": "ASUS ROG", "family": "asus_headset", "has_lighting": False},
    (0x0B05, 0x1A2A): {"id": "asus-delta-s-w", "name": "ASUS ROG Delta S Wireless", "brand": "ASUS ROG", "family": "asus_headset", "has_lighting": True},
    (0x0B05, 0x1B14): {"id": "asus-delta-2", "name": "ASUS ROG Delta II Wireless", "brand": "ASUS ROG", "family": "asus_headset", "has_lighting": True},
    (0x0B05, 0x1B26): {"id": "asus-rog-pelta", "name": "ASUS ROG Pelta Wireless", "brand": "ASUS ROG", "family": "asus_headset", "has_lighting": True},
    (0x0B05, 0x19FB): {"id": "asus-fusion-2", "name": "ASUS ROG Fusion II 500", "brand": "ASUS ROG", "family": "asus_headset", "wired": True, "has_lighting": True},
    (0x0B05, 0x18F7): {"id": "asus-theta-71", "name": "ASUS ROG Theta 7.1", "brand": "ASUS ROG", "family": "asus_headset", "wired": True, "has_lighting": True},
    (0x0B05, 0x1A4C): {"id": "asus-cetra-tws", "name": "ASUS ROG Cetra True Wireless", "brand": "ASUS ROG", "family": "asus_headset"},
    (0x0B05, 0x19B1): {"id": "asus-tuf-h1-w", "name": "ASUS TUF Gaming H1 Wireless", "brand": "ASUS TUF", "family": "asus_headset"},
    (0x0B05, 0x1953): {"id": "asus-tuf-h3-w", "name": "ASUS TUF Gaming H3 Wireless", "brand": "ASUS TUF", "family": "asus_headset"},
}

# Wildcard headset detection keywords for Wraith / ATK / MCHOSE / VXE / ASUS ROG/TUF wireless headsets
_WRAITH_HEADSET_KWS = (
    "neptune",
    "atk n9",
    "n9 pro",
    "n9 ultra",
    "n9 v2",
    "atk mercury",
    "mercury m1",
    "mercury i",
    "mchose v9",
    "mchose s9",
    "vxe v1",
    "siren v1",
    "wraith eva",
    "wraith sense",
)

_ASUS_HEADSET_KWS = (
    "rog delta",
    "rog strix go",
    "rog strix hs",
    "rog strix fusion",
    "rog pelta",
    "rog fusion",
    "rog theta",
    "rog cetra",
    "tuf gaming h1",
    "tuf gaming h3",
    "tuf h1",
    "tuf h3",
)


class UniversalHeadset(BaseDevice):
    """Multi-brand wireless gaming headset controller."""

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
        self._eq_gains: list[int] = [0] * 10
        self._surround_71: bool = False
        self.wired: bool = bool(meta.get("wired", False))
        self.has_lighting: bool = bool(
            meta.get("has_lighting", self.family in ("asus_headset", "corsair_void", "razer_headset"))
        )
        self.has_hw_eq: bool = bool(
            meta.get("has_hw_eq", self.family in ("steelseries_nova", "asus_headset"))
        )
        self.has_hw_71: bool = bool(
            meta.get("has_hw_71", self.family in ("asus_headset",))
        )
        self.single_color_hex: str | None = meta.get("single_color_hex")
        self._lighting: dict[str, Any] = {
            "mode": "fixed",
            "color": self.single_color_hex or "#ef4444",
            "brightness": 100,
        }
        raw_hint = meta.get("audio_hint")
        hints: list[str] = []
        if isinstance(raw_hint, (list, tuple)):
            hints.extend(str(h) for h in raw_hint if h)
        elif raw_hint:
            hints.append(str(raw_hint))
        if meta.get("hid_product"):
            hints.append(str(meta["hid_product"]))
        hints.append(str(meta["name"]))
        self.audio = AudioManager(
            hints,
            endpoint_id=meta.get("endpoint_id"),
            mic_endpoint_id=meta.get("mic_endpoint_id"),
            vendor_id=vendor_id,
            product_id=product_id,
        )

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

    def _xfer(self, packet: list[int], read_len: int = 64, timeout_ms: int = 350) -> list[int] | None:
        with self._lock:
            try:
                dev = self._ensure_open()
                drain_reports(dev, 64)
                require_write(dev.write(packet), len(packet))
                resp = dev.read(read_len, timeout_ms=timeout_ms)
                return list(resp) if resp else None
            except Exception:
                self._close_hid_locked()
                return None

    def _feature_xfer(self, packet: list[int], read_len: int = 64) -> list[int] | None:
        with self._lock:
            try:
                dev = self._ensure_open()
                require_write(dev.send_feature_report(packet), len(packet))
                resp = dev.get_feature_report(packet[0], read_len)
                return list(resp) if resp else None
            except Exception:
                self._close_hid_locked()
                return None

    @device_operation
    @cached_battery
    def get_battery(self) -> dict[str, Any]:
        """Query headset battery % using family-specific HID report."""
        if self.wired or self.family == "asus_fusion_300":
            return {"available": False, "percent": None, "charging": False, "wired": True}
        if self.family == "steelseries_nova":
            resp = self._xfer(([0x00, 0xB0] + [0] * 63)[:65])
            if resp and len(resp) >= 4 and resp[1] > 0:
                pct = max(0, min(100, resp[2] * 25))
                return {"available": True, "percent": pct, "charging": resp[3] == 1}
        elif self.family == "steelseries_arctis":
            resp = self._xfer(([0x06, 0x18] + [0] * 30)[:32])
            if resp and len(resp) >= 3 and 0 < resp[2] <= 100:
                return {"available": True, "percent": resp[2], "charging": False}
        elif self.family == "corsair_void":
            resp = self._xfer(([0xC9, 0x64] + [0] * 62)[:64])
            if resp and len(resp) >= 5 and resp[0] == 0x64:
                charging = bool(resp[2] & 0x80)
                pct = min(100, resp[2] & 0x7F)
                return {"available": pct > 0 or charging, "percent": pct, "charging": charging}
        elif self.family in ("hyperx_flight", "hyperx_alpha"):
            cmd = [0x21, 0xFF, 0x05] if self.family == "hyperx_flight" else [0x21, 0xBB, 0x0B]
            resp = self._xfer((cmd + [0] * 61)[:64])
            if resp and len(resp) >= 5:
                pct = min(100, resp[3] if self.family == "hyperx_alpha" else resp[4])
                if pct > 0:
                    return {"available": True, "percent": pct, "charging": False}
        elif self.family == "blk_5565":
            # BLK / ATK Neptune N9 / MCHOSE V9 / VXE Siren V1 protocol (FF90:0001 / FF10:0001 / FF02:0002)
            # Query 1: 55 65 01 -> Response: 55 65 <level> <state> (state 3=charging, 4=full, 26=standby)
            for pkt in (([0x00, 0x55, 0x65, 0x01] + [0] * 61)[:65], ([0x55, 0x65, 0x01] + [0] * 61)[:64]):
                resp = self._xfer(pkt, read_len=64, timeout_ms=220) or self._feature_xfer(pkt, read_len=64)
                if not resp or len(resp) < 4:
                    continue
                # Response may include leading report ID 0x00 or start directly with 0x55 0x65
                off = 1 if (len(resp) >= 5 and resp[0] == 0x00 and resp[1] == 0x55) else 0
                if len(resp) >= off + 4 and resp[off] == 0x55 and resp[off + 1] == 0x65:
                    level = resp[off + 2]
                    state = resp[off + 3]
                    if state == 26:  # headset asleep/disconnected from dongle
                        return {"available": False, "percent": None, "charging": False}
                    charging = state == 3
                    if state == 4:
                        level = 100
                    if 0 < level <= 100:
                        return {"available": True, "percent": level, "charging": charging}
            # Query 2: Compx/ATK 0xFF02 Report ID 0x08 cmd 0x04 fallback (for ATK N9 Ultra / Beibinghe dongles)
            cx_pkt = [0x08, 0x04] + [0] * 14
            cx_pkt.append((0x55 - (sum(cx_pkt) & 0xFF)) & 0xFF)
            resp = self._xfer(cx_pkt, read_len=17, timeout_ms=160)
            if resp and len(resp) >= 8 and resp[0] == 0x08 and resp[1] == 0x04:
                pct = min(100, resp[6])
                charging = resp[7] == 1
                if pct > 0 or charging:
                    return {"available": True, "percent": pct, "charging": charging}
        elif self.family == "asus_headset":
            # ASUS ROG / TUF wireless headset HID battery query (Delta S / Delta II / Pelta / Strix Go / TUF H1/H3)
            for cmd in ([0x00, 0x51, 0x05], [0x00, 0x12, 0x07]):
                resp = self._xfer((cmd + [0] * 62)[:65], read_len=64, timeout_ms=280)
                if resp and len(resp) >= 5:
                    # Common ASUS ROG response: [..., status, percent]
                    for idx in (4, 3, 2):
                        val = resp[idx]
                        if 1 <= val <= 100:
                            charging = resp[3] == 1 if idx == 4 else False
                            return {"available": True, "percent": val, "charging": charging}

        return {"available": False, "percent": None, "charging": False}

    @device_operation
    def set_sidetone(self, level: int) -> dict[str, Any]:
        """Set sidetone level (0-100) using family-specific HID packet."""
        if not self.supports("sidetone"):
            return {"ok": False, "error": "UNSUPPORTED"}
        clamped = max(0, min(100, int(level)))

        if self.family == "steelseries_nova":
            step = round((clamped / 100.0) * 3)
            if not self._xfer(([0x00, 0x39, step] + [0] * 62)[:65]):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "steelseries_arctis":
            val = round((clamped / 100.0) * 0x12)
            if not self._xfer(([0x06, 0x35, 0x01, 0x00, val] + [0] * 27)[:32]):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "corsair_void":
            val = round(200 + (clamped / 100.0) * 55) if clamped > 0 else 0
            if not self._xfer(([0xFF, 0x0B, 0x00, 0xFF, 0x04, 0x0E, 0xFF, 0x05, 0x01, 0x04, 0x00, val] + [0] * 52)[:64]):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "asus_headset":
            val = round((clamped / 100.0) * 100)
            if not self._xfer(([0x00, 0x51, 0x36, 0x01 if clamped > 0 else 0x00, val] + [0] * 60)[:65]):
                return {"ok": False, "error": "HID_WRITE_FAILED"}

        self._last_sidetone = clamped
        return {"ok": True, "sidetone": clamped}

    @device_operation
    def set_inactive_time(self, minutes: int) -> dict[str, Any]:
        """Set auto-sleep timeout in minutes (0 = never, 5, 15, 30, 60)."""
        if not self.supports("inactive_min"):
            return {"ok": False, "error": "UNSUPPORTED"}
        mins = max(0, min(90, int(minutes)))
        if self.family == "steelseries_nova":
            if not self._xfer(([0x00, 0xA3, mins] + [0] * 62)[:65]):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "steelseries_arctis":
            if not self._xfer(([0x06, 0x51, mins] + [0] * 29)[:32]):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "hyperx_alpha":
            if not self._xfer(([0x21, 0xBB, 0x12, mins] + [0] * 60)[:64]):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._last_inactive_min = mins
        return {"ok": True, "inactive_min": mins}

    @device_operation
    def set_mic_led_brightness(self, level: int) -> dict[str, Any]:
        """Set microphone mute LED brightness (0=Off, 1=Low, 2=Med, 3=High) on SteelSeries Nova."""
        if not self.supports("mic_led"):
            return {"ok": False, "error": "UNSUPPORTED"}
        lvl = max(0, min(3, int(level)))
        if self.family == "steelseries_nova":
            if not self._xfer(([0x00, 0xAE, lvl] + [0] * 62)[:65]):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._last_mic_led = lvl
        return {"ok": True, "mic_led": lvl}

    @device_operation
    def set_lighting(self, mode: str, color_hex: str = "#ef4444", brightness: int = 100) -> dict[str, Any]:
        """Set headset earcup LED / RGB lighting mode, color, and brightness."""
        if not self.supports("lighting"):
            return {"ok": False, "error": "UNSUPPORTED"}
        clean_mode = mode if mode in ("fixed", "breathing", "cycle", "off") else "fixed"
        clean_hex = (self.single_color_hex or color_hex or "#ef4444").strip()
        if not clean_hex.startswith("#") or len(clean_hex) != 7:
            clean_hex = "#ef4444"
        bright = max(0, min(100, int(brightness)))
        r = int(clean_hex[1:3], 16)
        g = int(clean_hex[3:5], 16)
        b = int(clean_hex[5:7], 16)

        mode_code = {"off": 0x00, "fixed": 0x01, "breathing": 0x02, "cycle": 0x03}[clean_mode]
        br_byte = 0 if clean_mode == "off" else max(1, round((bright / 100.0) * 255))

        if self.family == "asus_fusion_300":
            # C-Media CM6533 16-byte HID Output report (ASUS ROG Strix Fusion 300 LED control)
            if not self._xfer(([0x00, 0x51, 0x28, 0x00, 0x00, mode_code, br_byte, r, g, b] + [0] * 6)[:16], read_len=16, timeout_ms=120):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
            if not self._xfer(([0x00, 0x05, 0x01 if clean_mode != "off" else 0x00, mode_code, br_byte] + [0] * 11)[:16], read_len=16, timeout_ms=120):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "asus_headset":
            # ASUS ROG Aura 64-byte HID RGB packet
            if not self._xfer(([0x00, 0x51, 0x28, 0x00, 0x00, mode_code, r, g, b, br_byte] + [0] * 55)[:65], read_len=64, timeout_ms=140):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "corsair_void":
            if not self._xfer(([0xC8, 0x00, 0x00 if clean_mode == "off" else 0x01, r, g, b] + [0] * 58)[:64], read_len=64, timeout_ms=140):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "razer_headset":
            if not self._xfer(([0x00, 0x0F, 0x03, mode_code, r, g, b, br_byte] + [0] * 57)[:65], read_len=64, timeout_ms=140):
                return {"ok": False, "error": "HID_WRITE_FAILED"}

        self._lighting = {"mode": clean_mode, "color": clean_hex, "brightness": bright}
        return {"ok": True, "lighting": dict(self._lighting)}

    @device_operation
    def set_eq(self, gains: list[int]) -> dict[str, Any]:
        """Set 10-band headset EQ gains (-12..+12 dB) with hardware HID dispatch where supported."""
        if not self.supports("eq"):
            return {"ok": False, "error": "UNSUPPORTED"}
        if not isinstance(gains, list) or len(gains) != 10:
            return {"ok": False, "error": "10 bant EQ değeri gerekli"}
        clamped = [max(-12, min(12, int(v))) for v in gains]

        if self.family == "steelseries_nova":
            # SteelSeries Nova 10-band hardware EQ (offset +20)
            encoded = [max(0, min(40, v + 20)) for v in clamped]
            if not self._xfer(([0x00, 0x33, 0x00] + encoded + [0] * 52)[:65], read_len=64, timeout_ms=140):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "asus_fusion_300":
            encoded = [v & 0xFF for v in clamped]
            if not self._xfer(([0x00, 0x51, 0x20, 0x01] + encoded + [0, 0])[:16], read_len=16, timeout_ms=120):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "asus_headset":
            encoded = [v & 0xFF for v in clamped]
            if not self._xfer(([0x00, 0x51, 0x20, 0x01] + encoded + [0] * 51)[:65], read_len=64, timeout_ms=140):
                return {"ok": False, "error": "HID_WRITE_FAILED"}

        self._eq_gains = clamped
        return {"ok": True, "eq": list(self._eq_gains)}

    @device_operation
    def set_surround_71(self, enabled: bool) -> dict[str, Any]:
        """Toggle virtual 7.1 surround sound mode."""
        if not self.supports("surround_71"):
            return {"ok": False, "error": "UNSUPPORTED"}
        flag = 0x01 if enabled else 0x00
        if self.family == "asus_fusion_300":
            if not self._xfer(([0x00, 0x51, 0x10, flag] + [0] * 12)[:16], read_len=16, timeout_ms=120):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        elif self.family == "asus_headset":
            if not self._xfer(([0x00, 0x51, 0x10, flag] + [0] * 61)[:65], read_len=64, timeout_ms=140):
                return {"ok": False, "error": "HID_WRITE_FAILED"}
        self._surround_71 = bool(enabled)
        return {"ok": True, "surround_71": self._surround_71}

    def get_info(self) -> DeviceInfo:
        caps = ["audio"]
        if not self.wired and self.family in ("steelseries_nova", "steelseries_arctis", "corsair_void",
                                              "hyperx_flight", "hyperx_alpha", "blk_5565", "asus_headset"):
            caps.append("battery")
        if self.family in ("steelseries_nova", "steelseries_arctis", "corsair_void", "asus_headset"):
            caps.append("sidetone")
        if not self.wired and self.family in ("steelseries_nova", "steelseries_arctis", "hyperx_alpha"):
            caps.append("inactive_min")
        if self.family == "steelseries_nova":
            caps.append("mic_led")
        if self.has_lighting and self.family in ("asus_fusion_300", "asus_headset", "corsair_void", "razer_headset"):
            caps.append("lighting")
        if self.has_hw_eq and self.family in ("steelseries_nova", "asus_fusion_300", "asus_headset"):
            caps.append("eq")
        if self.has_hw_71 and self.family in ("asus_fusion_300", "asus_headset"):
            caps.append("surround_71")
        return DeviceInfo(
            id=self.meta["id"],
            name=self.meta["name"],
            brand=self.meta["brand"],
            category="headset",
            vendor_id=self.vendor_id,
            product_id=self.product_id,
            connected=True,
            capabilities=caps,
            extra={"family": self.family, "wired": self.wired, "has_lighting": self.has_lighting},
        )

    @device_operation
    def get_state(self) -> dict[str, Any]:
        audio = self.audio.get_audio_state()
        return {
            "matched_endpoint": audio.get("matched_endpoint", False),
            "endpoint_id": audio.get("endpoint_id"),
            "endpoint_name": audio.get("endpoint_name"),
            "capabilities": self.get_info().capabilities,
            "id": self.meta["id"],
            "name": self.meta["name"],
            "brand": self.meta["brand"],
            "family": self.family,
            "wired": self.wired,
            "has_lighting": self.has_lighting,
            "has_hw_eq": self.has_hw_eq,
            "has_hw_71": self.has_hw_71,
            "single_color_hex": self.single_color_hex,
            "lighting": dict(self._lighting),
            "eq": list(self._eq_gains),
            "surround_71": self._surround_71,
            "battery": self.get_battery(),
            "sidetone": self._last_sidetone,
            "inactive_min": self._last_inactive_min,
            "mic_led": self._last_mic_led,
            "audio": audio,
        }

    @classmethod
    def detect_all(cls, interfaces=None) -> list[UniversalHeadset]:
        found: list[UniversalHeadset] = []
        seen: set[tuple[int, int]] = set()
        by_pair: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for d in (hid.enumerate() if interfaces is None else interfaces):
            by_pair.setdefault((d["vendor_id"], d["product_id"]), []).append(d)

        for key, ifaces in by_pair.items():
            if key in seen:
                continue
            vid, pid = key
            # Prefer FF90 / FF10 / vendor-defined HID page (>= 0xFF00), fallback to audio interface 3/4/5
            vendor_iface = (
                next((x for x in ifaces if x.get("usage_page") in (0xFF90, 0xFF10, 0xFF82)), None)
                or next((x for x in ifaces if (x.get("usage_page") or 0) >= 0xFF00), None)
                or next((x for x in ifaces if x.get("interface_number") in (3, 4, 5)), None)
            )
            if vendor_iface is None:
                continue

            prod = next((x.get("product_string") for x in ifaces if x.get("product_string")), "") or ""
            mfr = next((x.get("manufacturer_string") for x in ifaces if x.get("manufacturer_string")), "") or ""

            if key in HEADSET_MODELS:
                seen.add(key)
                meta_copy = dict(HEADSET_MODELS[key])
                if prod.strip():
                    meta_copy["hid_product"] = prod.strip()
                found.append(cls(vendor_iface["path"], vid, pid, meta_copy))
                continue

            combined = f"{mfr} {prod}".lower()

            # Wildcard 1: Wraith / ATK Neptune N9 / N9 V2 / Mercury / MCHOSE V9 / VXE Siren V1
            is_wraith_hs = any(kw in combined for kw in _WRAITH_HEADSET_KWS) or (
                ("atk" in combined or "mchose" in combined or "vxe" in combined or "wraith" in combined)
                and any(w in combined for w in ("headset", "headphone", "audio", "n9", "v9", "s9", "eva"))
            )
            if is_wraith_hs:
                brand = "ATK" if "atk" in combined or "neptune" in combined or "mercury" in combined else (
                    "MCHOSE" if "mchose" in combined else ("VXE" if "vxe" in combined or "siren" in combined else "Wraith")
                )
                clean_name = prod.strip() or f"{brand} Wireless Headset"
                audio_hint = clean_name
                for suffix in (" dongle", " receiver", " 2.4g", " wireless"):
                    audio_hint = audio_hint.replace(suffix, "").replace(suffix.title(), "").replace(suffix.upper(), "")
                audio_hint = audio_hint.strip() or brand
                meta = {
                    "id": f"hs-{vid:04x}-{pid:04x}",
                    "name": clean_name,
                    "brand": brand,
                    "family": "blk_5565",
                    "audio_hint": audio_hint,
                }
                seen.add(key)
                found.append(cls(vendor_iface["path"], vid, pid, meta))
                continue

            # Wildcard 2: ASUS ROG / TUF external headsets on VID 0x0B05 (never internal laptop HIDI2C)
            if vid == 0x0B05 and "hidi2c" not in combined and any(kw in combined for kw in _ASUS_HEADSET_KWS):
                brand = "ASUS TUF" if "tuf" in combined else "ASUS ROG"
                clean_name = prod.strip() or f"{brand} Headset"
                meta = {
                    "id": f"asus-hs-{pid:04x}",
                    "name": clean_name,
                    "brand": brand,
                    "family": "asus_headset",
                    "audio_hint": prod.strip() or brand,
                }
                seen.add(key)
                found.append(cls(vendor_iface["path"], vid, pid, meta))

        return found
