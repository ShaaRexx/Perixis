"""Perixis WebView bridge — device views."""
from __future__ import annotations

from typing import Any
from core.catalog_updater import APP_VERSION
from core.support import describe
from core.battery_history import BatteryHistory
from devices.brands.asus.mouse import AsusRogMouse
from devices.protocols.compx import CompxMouse
from devices.categories.gamepad import UniversalGamepad
from devices.generic.usb import GenericUSBDevice
from devices.categories.headset import UniversalHeadset
from devices.brands.logitech.g733 import LogitechG733
from devices.brands.logitech.mouse import LogitechGMouse, LOGITECH_VID
from devices.brands.wraith.w1 import WraithW1


class DeviceViews:
    def get_support_catalog(self):
        from core.support_catalog import inventory
        with self.manager.device_lock:
            entries = list(self.manager.catalog)
        return inventory(entries)

    def current_devices(self) -> list[dict[str, Any]]:
        with self.manager.device_lock:
            return [dev.get_info().to_dict() for dev in self.manager.list_devices().values()]

    def scan_devices(self, reset_hidden: bool = False) -> list[dict[str, Any]]:
        with self.manager.device_lock:
            # Older WebViews pass True on refresh. A scan must never revoke user hides.
            found = self.manager.scan()
            self._hydrate_g733_from_config()
            return found

    def get_all_batteries(self) -> dict[str, dict[str, Any]]:
        """Return live battery status for ALL connected wireless devices immediately."""
        with self.manager.device_lock:
            result: dict[str, dict[str, Any]] = {}
            for dev_id, dev in self.manager.list_devices().items():
                try:
                    if hasattr(dev, "get_battery"):
                        result[dev_id] = dev.get_battery()
                        if isinstance(self.monitor.history, BatteryHistory):
                            result[dev_id] = {**result[dev_id], "remaining_min":
                                              self.monitor.history.remaining(dev_id, result[dev_id])}
                except Exception:
                    continue
            return result

    def get_overview_state(self, compact: bool = False) -> dict[str, Any]:
        """Single fast dynamic snapshot for Command Overview & Flyout across ALL connected devices."""
        with self.manager.device_lock:
            cfg = self.config.get_all()
            master_audio = self.get_master_audio()
            devices_summary: list[dict[str, Any]] = []
            any_win_lock = self.global_win_blocker.enabled

            for dev_id, dev in self.manager.list_devices().items():
                if compact and len(devices_summary) == 4:
                    break
                info = dev.get_info()
                item: dict[str, Any] = {
                    "id": info.id,
                    "name": info.name,
                    "brand": info.brand,
                    "category": info.category,
                    "battery": {"available": False, "percent": None, "charging": False},
                    "stats": [],
                }
                try:
                    if hasattr(dev, "get_battery") and not isinstance(dev, WraithW1):
                        item["battery"] = dev.get_battery()
                    if compact and item["battery"].get("available"):
                        devices_summary.append(item)
                        continue
                    if isinstance(dev, (LogitechG733, UniversalHeadset)):
                        aud = dev.audio.get_audio_state()
                        if aud.get("matched_endpoint"):
                            item["stats"].append({"label": "Ses", "value": f"{aud['output_volume']}%"})
                        if aud.get("mic_matched_endpoint"):
                            value = "Kapalı" if aud["mic_muted"] else f"{aud['mic_volume']}%"
                            item["stats"].append({"label": "Mikrofon", "value": value})
                    elif isinstance(dev, WraithW1):
                        live = dev.read_status_report()
                        item["battery"] = dev.battery_snapshot(live)
                        if live.get("polling_hz"):
                            item["stats"].append({"label": "Polling", "value": f"{live['polling_hz']} Hz"})
                        if live.get("active_dpi"):
                            item["stats"].append({"label": "DPI", "value": str(live["active_dpi"])})
                    elif info.category == "keyboard":
                        item["stats"] = [{"label": "Win Kilidi", "value": "Kilitli" if any_win_lock else "Açık"}]
                    elif isinstance(dev, (LogitechGMouse, CompxMouse, AsusRogMouse)):
                        # Overview needs no Windows pointer settings or full editor state.
                        st = dev.overview_stats() if not isinstance(dev, AsusRogMouse) else {}
                        item["hw_write_verified"] = getattr(dev, "hw_write_verified", True)
                        if "polling_rate" in info.capabilities and st.get("polling_hz"):
                            item["stats"].append({"label": "Polling", "value": f"{st['polling_hz']} Hz"})
                        if "dpi" in info.capabilities and st.get("dpi"):
                            item["stats"].append({"label": "DPI", "value": str(st["dpi"])})
                    elif isinstance(dev, UniversalGamepad):
                        item["stats"] = [{"label": "Tip", "value": info.brand}]
                    elif isinstance(dev, GenericUSBDevice):
                        item["stats"] = [{"label": "Durum", "value": "Bağlı"}]
                except Exception:
                    pass
                devices_summary.append(item)

            active_pid = self.profiles.temporary_id or cfg["app"].get("active_profile_id", "default")
            profiles = cfg.get("profiles", [])
            active_profile = next((p for p in profiles if p["id"] == active_pid), None)

            return {
                "lighting": None if compact else self.profiles.lighting.overview(
                    cfg["app"], bool(self.monitor.display.handle.value)),
                "devices_summary": devices_summary,
                "master_audio": master_audio,
                "win_key_lock": any_win_lock,
                "profiles": profiles,
                "active_profile_id": active_pid,
                "active_profile_name": active_profile["name"] if active_profile else "Varsayılan",
                "game_status": self.monitor.get_game_status(),
            }

    def headset_mic_status(self) -> dict[str, dict[str, Any]]:
        """Refresh only microphone endpoints affected by the overview mute action."""
        result = {}
        with self.manager.device_lock:
            for device_id, dev in self.manager.list_devices().items():
                if isinstance(dev, (LogitechG733, UniversalHeadset)):
                    state = dev.audio.get_audio_state()
                    if state.get("mic_matched_endpoint"):
                        result[device_id] = {"muted": state["mic_muted"], "volume": state["mic_volume"]}
        return result

    def set_any_win_key_lock(self, enabled: bool) -> dict[str, Any]:
        """Toggle Windows key lock universally on ANY PC/laptop + connected keyboards."""
        with self.manager.device_lock:
            val = bool(enabled)
            actual = self.global_win_blocker.set_enabled(val)
            if actual != val:
                return {"ok": False, "error": "HOOK_FAILED"}
            return {"ok": True, "win_key_lock": actual}

    def get_diagnostics_report(self) -> dict[str, Any]:
        """Privacy-safe hardware & driver diagnostics report for troubleshooting on any PC."""
        with self.manager.device_lock:
            detected = []
            for dev_id, dev in self.manager.list_devices().items():
                info = dev.get_info()
                detected.append({
                    "id": dev_id,
                    "name": info.name,
                    "brand": info.brand,
                    "category": info.category,
                    "driver": type(dev).__name__,
                    "vid": f"0x{info.vendor_id:04X}",
                    "pid": f"0x{info.product_id:04X}",
                    "capabilities": info.capabilities,
                    "support": describe(info.category, info.capabilities, (info.vendor_id, info.product_id)),
                })
            return {
                "app_version": APP_VERSION,
                "detected_devices": detected,
                "unknown_devices": self.manager.discover_unknown_devices(),
            }

    def get_device_state(self, device_id: str) -> dict[str, Any]:
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if dev is None:
                return {"ok": False, "error": f"Device '{device_id}' not found"}
            try:
                state = dev.get_state()
            except Exception as exc:
                return {"ok": False, "error": str(exc), "id": device_id}
            if isinstance(state.get("battery"), dict) and isinstance(self.monitor.history, BatteryHistory):
                state["battery"] = {**state["battery"], "remaining_min":
                                    self.monitor.history.remaining(device_id, state["battery"])}
            if device_id == "logitech-g733":
                saved = self.config.get_all()["g733"]
                state["sync_zones"] = bool(saved.get("sync_zones", False))
                state["colorway"] = saved.get("colorway", "white")
            if "capabilities" in state:
                # Use the actual read, including feature or endpoint failures.
                caps = list(state["capabilities"])
                if "eq" in caps:
                    state["eq_slots"] = self.config.get_headset_settings(device_id).get("eq_slots", {})
                audio = state.get("audio") or {}
                if "audio" in caps and not (audio.get("matched_endpoint") or audio.get("mic_matched_endpoint")):
                    caps.remove("audio")
                # Logitech feature discovery may do I/O, so reuse the live state.
                if isinstance(dev, LogitechGMouse):
                    state["support"] = describe("mouse", caps, (LOGITECH_VID, dev.product_id))
                else:
                    info = dev.get_info()
                    state["support"] = describe(info.category, caps, (info.vendor_id, info.product_id))
            return state
