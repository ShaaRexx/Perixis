"""Perixis WebView bridge — device controls."""
from __future__ import annotations

from typing import Any
from devices.brands.asus.mouse import AsusRogMouse
from devices.protocols.compx import CompxMouse
from devices.protocols import xinput
from devices.categories.gamepad import UniversalGamepad
from devices.brands.gamepower.keyboard import GamepowerKeyboard
from devices.generic.usb import GenericUSBDevice
from devices.categories.headset import UniversalHeadset
from devices.brands.logitech.g733 import LogitechG733
from devices.brands.logitech.mouse import LogitechGMouse
from devices.brands.wraith.w1 import WraithW1


class DeviceControls:
    # --- Logitech G733 controls ---
    def _get_g733(self) -> LogitechG733 | None:
        with self.manager.device_lock:
            dev = self.manager.get("logitech-g733")
            return dev if isinstance(dev, LogitechG733) else None

    def g733_get_battery(self) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_g733()
            if not dev:
                return {"ok": False, "error": "DISCONNECTED", "available": False, "percent": None, "charging": False}
            return dev.get_battery()

    def g733_set_rgb(
        self, zone: int, mode: str, color_hex: str, brightness: int, speed_ms: int
    ) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_g733()
            if not dev:
                return {"ok": False, "error": "Logitech G733 bağlı değil"}
            res = dev.set_rgb_zone(zone, mode, color_hex, brightness, speed_ms)
            if res.get("ok"):
                self.config.update_g733_rgb(res["zone"], res["mode"], res["color"], res["brightness"], res["speed"])
            return res

    def g733_set_sync_zones(self, synced: bool) -> dict[str, Any]:
        self.config.set_g733_sync_zones(bool(synced))
        return {"ok": True, "sync_zones": bool(synced)}

    def g733_set_colorway(self, colorway: str) -> dict[str, Any]:
        val = self.config.set_g733_colorway(colorway)
        self.config.set_device_colorway("logitech-g733", val)
        return {"ok": True, "colorway": val}

    def get_device_colorways(self) -> dict[str, str]:
        return self.config.get_device_colorways()

    def set_device_colorway(self, device_id: str, colorway: str) -> dict[str, Any]:
        if device_id == "logitech-g733":
            self.config.set_g733_colorway(colorway)
        mapping = self.config.set_device_colorway(device_id, colorway)
        return {"ok": True, "colorways": mapping, "colorway": colorway}

    def g733_set_sidetone(self, level: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_g733()
            if not dev:
                return {"ok": False, "error": "Logitech G733 bağlı değil"}
            res = dev.set_sidetone(level)
            if res.get("ok"):
                self.config.set_g733_sidetone(res["sidetone"])
            return res

    def g733_set_eq(self, gains: list[int]) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_g733()
            if not dev:
                return {"ok": False, "error": "Logitech G733 bağlı değil"}
            res = dev.set_eq_bands(gains)
            if res.get("ok"):
                self.config.set_g733_eq(res["gains"])
            return res

    def save_eq_slot(self, device_id: str, slot: str, gains: list[int]) -> dict[str, Any]:
        """Keep user snapshots separate from the last applied hardware EQ."""
        from core.backup import check_eq
        if slot not in ("A", "B", "C"):
            return {"ok": False, "error": "INVALID_SLOT"}
        try:
            check_eq(gains)
        except ValueError:
            return {"ok": False, "error": "INVALID_EQ"}
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, (UniversalHeadset, LogitechG733)) or not dev.supports("eq"):
                return {"ok": False, "error": "UNSUPPORTED"}
            slots = self.config.get_headset_settings(device_id).get("eq_slots", {})
            slots[slot] = list(gains)
            self.config.set_headset_setting(device_id, "eq_slots", slots)
            return {"ok": True, "slots": slots}

    def g733_reapply_saved(self) -> dict[str, Any]:
        return self.monitor.apply_g733_saved_settings()

    def g733_set_volume(self, percent: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_g733()
            if not dev:
                return {"ok": False, "error": "Logitech G733 bağlı değil"}
            return dev.audio.set_output_volume(percent)

    def g733_set_mute(self, muted: bool) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_g733()
            if not dev:
                return {"ok": False, "error": "Logitech G733 bağlı değil"}
            return dev.audio.set_output_mute(muted)

    def g733_set_mic_volume(self, percent: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_g733()
            if not dev:
                return {"ok": False, "error": "Logitech G733 bağlı değil"}
            return dev.audio.set_mic_volume(percent)

    def g733_set_mic_mute(self, muted: bool) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_g733()
            if not dev:
                return {"ok": False, "error": "Logitech G733 bağlı değil"}
            return dev.audio.set_mic_mute(muted)

    # --- Wraith W1 controls ---
    def _get_w1(self) -> WraithW1 | None:
        with self.manager.device_lock:
            dev = self.manager.get("wraith-w1")
            return dev if isinstance(dev, WraithW1) else None

    def w1_get_status(self) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "DISCONNECTED", "battery_available": False}
            return dev.read_status_report()

    def w1_set_dpi(self, slot: int, dpi: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_dpi(slot, dpi)

    def w1_switch_dpi_slot(self, slot: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.switch_dpi_slot(slot)

    def w1_set_polling_rate(self, hz: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_polling_rate(hz)

    def w1_set_lod(self, lod_mm: float) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_lod(lod_mm)

    def w1_set_motion_sync(self, enabled: bool) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_motion_sync(enabled)

    def w1_set_angle_snap(self, enabled: bool) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_angle_snap(enabled)

    def w1_set_ripple(self, enabled: bool) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_ripple(enabled)

    def w1_set_debounce(self, ms: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_debounce(ms)

    def w1_set_sleep_timer(self, seconds: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_sleep_timer(seconds)

    def w1_set_pointer_speed(self, speed: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_pointer_speed(speed)

    def w1_set_enhance_precision(self, enabled: bool) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_w1()
            if not dev:
                return {"ok": False, "error": "Wraith W1 bağlı değil"}
            return dev.set_enhance_precision(enabled)

    # --- Gamepower Keyboard controls ---
    def _get_kb(self) -> GamepowerKeyboard | None:
        with self.manager.device_lock:
            dev = self.manager.get("gamepower-kb")
            return dev if isinstance(dev, GamepowerKeyboard) else None

    def kb_set_win_key_lock(self, enabled: bool) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_kb()
            if not dev:
                return {"ok": False, "error": "Klavye bağlı değil"}
            return dev.set_win_key_lock(enabled)

    def kb_media(self, action: str) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self._get_kb()
            if not dev:
                return {"ok": False, "error": "Klavye bağlı değil"}
            return dev.trigger_media(action)

    # --- Generic Custom Device Controls ---
    def generic_set_audio(self, device_id: str, kind: str, value: Any) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, GenericUSBDevice) or not dev.audio:
                return {"ok": False, "error": "UNSUPPORTED"}
            if kind == "out_vol":
                return dev.audio.set_output_volume(int(value))
            if kind == "out_mute":
                return dev.audio.set_output_mute(bool(value))
            if kind == "mic_vol":
                return dev.audio.set_mic_volume(int(value))
            if kind == "mic_mute":
                return dev.audio.set_mic_mute(bool(value))
            return {"ok": False, "error": "UNSUPPORTED"}

    def generic_set_mouse(self, device_id: str, kind: str, value: Any) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, GenericUSBDevice):
                return {"ok": False, "error": "UNSUPPORTED"}
            if kind == "speed":
                return dev.set_pointer_speed(int(value))
            if kind == "epp":
                return dev.set_enhance_precision(bool(value))
            return {"ok": False, "error": "UNSUPPORTED"}

    def generic_set_keyboard(self, device_id: str, kind: str, value: Any) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, GenericUSBDevice):
                return {"ok": False, "error": "UNSUPPORTED"}
            if kind == "win_lock":
                return dev.set_win_key_lock(bool(value))
            if kind == "media":
                return dev.trigger_media(str(value))
            return {"ok": False, "error": "UNSUPPORTED"}

    # --- Multi-Brand Family Device Controls ---
    def family_headset_set(self, device_id: str, kind: str, value: Any) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, UniversalHeadset):
                return {"ok": False, "error": "UNSUPPORTED"}
            if kind == "sidetone":
                res = dev.set_sidetone(int(value))
                if res.get("ok"):
                    self.config.set_headset_setting(device_id, "sidetone", res["sidetone"])
                return res
            if kind == "inactive_min":
                res = dev.set_inactive_time(int(value))
                if res.get("ok"):
                    self.config.set_headset_setting(device_id, "inactive_min", res["inactive_min"])
                return res
            if kind == "mic_led":
                if type(value) is not int or not 0 <= value <= 3:
                    return {"ok": False, "error": "INVALID_VALUE"}
                res = dev.set_mic_led_brightness(value)
                if res.get("ok"):
                    self.config.set_headset_setting(device_id, kind, res[kind])
                return res
            if kind == "eq":
                res = dev.set_eq(list(value) if isinstance(value, list) else [])
                if res.get("ok"):
                    self.config.set_headset_setting(device_id, "eq", res["eq"])
                return res
            if kind == "lighting" and isinstance(value, dict):
                res = dev.set_lighting(
                    str(value.get("mode", "fixed")),
                    str(value.get("color", "#ef4444")),
                    int(value.get("brightness", 100)),
                )
                if res.get("ok"):
                    self.config.set_headset_setting(device_id, "lighting", res["lighting"])
                return res
            if kind == "surround_71":
                res = dev.set_surround_71(bool(value))
                if res.get("ok"):
                    self.config.set_headset_setting(device_id, "surround_71", res["surround_71"])
                return res
            if kind == "out_vol":
                return dev.audio.set_output_volume(int(value))
            if kind == "out_mute":
                return dev.audio.set_output_mute(bool(value))
            if kind == "mic_vol":
                return dev.audio.set_mic_volume(int(value))
            if kind == "mic_mute":
                return dev.audio.set_mic_mute(bool(value))
            return {"ok": False, "error": "UNSUPPORTED"}

    def family_mouse_set(self, device_id: str, kind: str, value: Any) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, (LogitechGMouse, CompxMouse, AsusRogMouse)):
                return {"ok": False, "error": "UNSUPPORTED"}
            capability = {"switch_slot": "dpi_slot", "polling": "polling_rate",
                          "speed": "pointer_speed", "epp": "enhance_precision"}.get(kind, kind)
            if capability not in ("pointer_speed", "enhance_precision") and not dev.supports(capability):
                return {"ok": False, "error": "UNSUPPORTED"}
            adv = isinstance(dev, (CompxMouse, AsusRogMouse))
            if kind == "dpi":
                return dev.set_dpi(int(value))
            if kind == "dpi_slot" and adv and isinstance(value, dict):
                return dev.set_dpi_slot(int(value["slot"]), int(value["dpi"]))
            if kind == "switch_slot" and adv:
                return dev.switch_dpi_slot(int(value))
            if kind == "polling":
                return dev.set_polling_rate(int(value))
            if kind == "lod" and adv:
                return dev.set_lod(float(value))
            if kind == "debounce" and adv:
                return dev.set_debounce(int(value))
            if kind == "motion_sync" and adv:
                return dev.set_motion_sync(bool(value))
            if kind == "ripple" and adv:
                return dev.set_ripple(bool(value))
            if kind == "angle_snap" and adv:
                return dev.set_angle_snap(bool(value))
            if kind == "sleep" and adv:
                return dev.set_sleep_timer(int(value))
            if kind == "speed":
                return dev.set_pointer_speed(int(value))
            if kind == "epp":
                return dev.set_enhance_precision(bool(value))
            return {"ok": False, "error": "UNSUPPORTED"}

    # --- Universal Gamepad Controls ---
    def gamepad_inputs(self, device_id: str) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, UniversalGamepad) or dev.xinput_slot is None:
                return {"ok": False}
            return xinput.read_inputs(dev.xinput_slot)

    def gamepad_test_vibration(self, device_id: str, left_pct: int = 60, right_pct: int = 60) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, UniversalGamepad):
                return {"ok": False, "error": "Gamepad bağlı değil"}
            return dev.test_vibration(left_pct, right_pct)

    def gamepad_set_lightbar(self, device_id: str, color_hex: str) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, UniversalGamepad):
                return {"ok": False, "error": "Gamepad bağlı değil"}
            result = dev.set_lightbar(color_hex)
            if result.get("ok") and device_id in self.config.get_all()["app"].get("lightbars", {}):
                from core.lighting import save_bar
                save_bar(self.config, device_id, result["color"])
            return result

    def gamepad_set_triggers(self, device_id: str, mode: str) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, UniversalGamepad):
                return {"ok": False, "error": "Gamepad bağlı değil"}
            return dev.set_adaptive_triggers(mode)

    def gamepad_set_player_leds(self, device_id: str, count: int) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, UniversalGamepad):
                return {"ok": False, "error": "Gamepad bağlı değil"}
            return dev.set_player_leds(count)
