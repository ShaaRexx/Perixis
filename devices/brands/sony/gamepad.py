"""Sony USB output controls. Callers must advertise the matching capability."""
from typing import Any

import hid

from core.device_base import device_operation, require_write


class SonyGamepadControls:
    @device_operation
    def set_lightbar(self, color_hex: str) -> dict[str, Any]:
        """Set RGB Lightbar color on Sony DualSense / DualShock 4 over USB HID."""
        hex_clean = (color_hex or "#38bdf8").lstrip("#")
        if len(hex_clean) != 6:
            hex_clean = "38bdf8"
        r, g, b = int(hex_clean[0:2], 16), int(hex_clean[2:4], 16), int(hex_clean[4:6], 16)

        if not self.supports("lightbar"):
            return {"ok": False, "error": "Lightbar sadece DualSense / DualShock 4 destekler"}

        dev = hid.device()
        try:
            dev.open_path(self.hid_path)
            if self.kind == "dualsense":
                # DualSense USB Output Report 0x02 (48 bytes): valid_flag1 bit 2 = lightbar
                pkt = [0] * 48
                pkt[0] = 0x02
                pkt[2] = 0x04  # Lightbar color flag
                pkt[45] = r
                pkt[46] = g
                pkt[47] = b
                require_write(dev.write(pkt), len(pkt))
            else:
                # DualShock 4 USB Output Report 0x05 (32 bytes)
                pkt = [0] * 32
                pkt[0] = 0x05
                pkt[1] = 0xFF
                pkt[6] = r
                pkt[7] = g
                pkt[8] = b
                require_write(dev.write(pkt), len(pkt))
            self._last_lightbar = f"#{hex_clean}"
            return {"ok": True, "color": self._last_lightbar}
        finally:
            dev.close()

    @device_operation
    def set_adaptive_triggers(self, mode: str) -> dict[str, Any]:
        """Set Sony DualSense adaptive trigger effect ('off' | 'resistance' | 'weapon')."""
        m = (mode or "off").lower()
        if not self.supports("triggers"):
            return {"ok": False, "error": "Adaptive Trigger yalnızca Sony DualSense destekler"}
        dev = hid.device()
        try:
            dev.open_path(self.hid_path)
            pkt = [0] * 48
            pkt[0] = 0x02
            pkt[1] = 0x0C  # valid_flag0: right (0x04) + left (0x08) trigger effects
            if m == "resistance":
                # Continuous resistance (mode 0x01, start=1, force=200)
                pkt[11], pkt[12], pkt[13] = 0x01, 0x01, 0xC8
                pkt[22], pkt[23], pkt[24] = 0x01, 0x01, 0xC8
            elif m == "weapon":
                # Section resistance / weapon click (mode 0x02, start=2, end=6, force=220)
                pkt[11], pkt[12], pkt[13], pkt[14] = 0x02, 0x02, 0x06, 0xDC
                pkt[22], pkt[23], pkt[24], pkt[25] = 0x02, 0x02, 0x06, 0xDC
            else:
                pkt[11] = 0x05  # Off
                pkt[22] = 0x05
            require_write(dev.write(pkt), len(pkt))
            self._trigger_mode = m
            return {"ok": True, "trigger_mode": m}
        finally:
            dev.close()

    @device_operation
    def set_player_leds(self, count: int) -> dict[str, Any]:
        """Set DualSense player indicator LEDs (0..4)."""
        cnt = max(0, min(4, int(count)))
        if not self.supports("player_leds"):
            return {"ok": False, "error": "Player LED yalnızca Sony DualSense destekler"}
        bit_map = {0: 0x00, 1: 0x04, 2: 0x0A, 3: 0x15, 4: 0x1B}
        dev = hid.device()
        try:
            dev.open_path(self.hid_path)
            pkt = [0] * 48
            pkt[0] = 0x02
            pkt[2] = 0x10  # valid_flag1: player LEDs
            pkt[44] = bit_map.get(cnt, 0x04)
            require_write(dev.write(pkt), len(pkt))
            self._player_leds = cnt
            return {"ok": True, "player_leds": cnt}
        finally:
            dev.close()
