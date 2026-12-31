"""Perixis — Unified Peripheral Control Desktop App.

Entry point that launches the native pywebview window, system tray icon,
persistent config manager, and background battery/auto-reapply monitor.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any


def _unblock_motw_dlls() -> None:
    """Strip Windows Mark-of-the-Web (Zone.Identifier) from bundled DLLs before clr/pythonnet loads.

    When users download Perixis-Windows.zip from GitHub and extract it, Windows Explorer copies
    Zone.Identifier onto every DLL, causing .NET Framework (netfx) to block Python.Runtime.dll.
    """
    if not getattr(sys, "frozen", False) or os.name != "nt":
        return
    root = Path(sys.executable).parent
    dll = root / "_internal" / "pythonnet" / "runtime" / "Python.Runtime.dll"
    try:
        if dll.is_file() and dll.resolve() == root.resolve() / dll.relative_to(root) and dll.stat().st_nlink == 1:
            os.remove(f"{dll}:Zone.Identifier")
    except OSError:
        pass


_unblock_motw_dlls()

import pystray
import webview
from PIL import Image, ImageDraw

from core.app_scanner import list_installed_apps
from core.audio_manager import (
    _AUDIO_STA,
    AudioEndpointWatcher,
    get_app_audio_sessions,
    get_default_audio_state,
    get_mixer_snapshot,
    list_audio_endpoints,
    set_app_audio_mute,
    set_app_audio_volume,
    set_default_audio_endpoint,
    set_default_mic_mute,
    set_default_mic_volume,
    set_default_output_mute,
    set_default_output_volume,
)
from core.battery_tray import BatteryTrayIcon, GuidTrayIcon
from core.catalog_updater import APP_VERSION, load_effective_catalog, update_catalog_from_url
from core.config_manager import ConfigManager
from core.hotkeys import GlobalHotkeyManager, parse_combo
from core.macro_engine import MouseMacroEngine
from core.monitor import BackgroundMonitor
from core.profiles import ProfileEngine
from core.scanner import DeviceManager
from core.updater import (
    DEFAULT_GITHUB_REPO,
    check_for_updates,
    consume_just_updated_marker,
    download_and_launch_updater,
    update_session,
)
from devices.asus_mouse import AsusRogMouse
from devices.compx_mouse import CompxMouse
from devices.gamepad_family import UniversalGamepad
from devices.generic_keyboard import GamepowerKeyboard, GLOBAL_WIN_BLOCKER
from devices.generic_usb import GenericUSBDevice, probe_usb_protocol
from devices.headset_family import UniversalHeadset
from devices.logitech_g733 import LogitechG733
from devices.logitech_mouse import LogitechGMouse
from devices.wraith_w1 import WraithW1

if getattr(sys, "frozen", False):
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    BASE_DIR = Path(__file__).resolve().parent
UI_PATH = BASE_DIR / "ui" / "index.html"
FLYOUT_PATH = BASE_DIR / "ui" / "flyout.html"


def _create_tray_icon_image() -> Image.Image:
    """Load custom Perixis logo for the system tray icon (with clean fallback)."""
    logo_path = BASE_DIR / "ui" / "assets" / "perixis_logo.png"
    if logo_path.exists():
        try:
            return Image.open(logo_path).convert("RGBA").resize((64, 64), Image.LANCZOS)
        except Exception:
            pass
    img = Image.new("RGBA", (64, 64), (15, 23, 42, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (4, 4, 60, 60),
        radius=14,
        fill=(15, 23, 42, 255),
        outline=(56, 189, 248, 255),
        width=4,
    )
    draw.ellipse((18, 18, 46, 46), outline=(168, 85, 247, 255), width=5)
    draw.ellipse((27, 27, 37, 37), fill=(56, 189, 248, 255))
    return img


class GearHubAPI:
    """Python backend API exposed to the pywebview frontend."""

    def __init__(
        self,
        manager: DeviceManager,
        config: ConfigManager,
        profiles: ProfileEngine,
        monitor: BackgroundMonitor,
    ):
        self.manager = manager
        self.config = config
        self.profiles = profiles
        self.monitor = monitor
        self.hotkeys: GlobalHotkeyManager | None = None
        self.macro_engine: MouseMacroEngine | None = None
        self.on_tray_battery_toggle = None
        self.on_open_main = None
        self.on_hide_flyout = None
        self.on_quit_app = None
        self.global_win_blocker = profiles.global_win_blocker
        self._hydrate_g733_from_config()

    def _hydrate_g733_from_config(self) -> None:
        with self.manager.device_lock:
            dev = self._get_g733()
            if dev:
                saved = self.config.get_all()["g733"]
                for zone in (0, 1):
                    z = saved["rgb"].get(str(zone))
                    if isinstance(z, dict):
                        dev._last_rgb[zone] = dict(z)
                dev._last_sidetone = int(saved.get("sidetone", 0))
            # Hydrate persisted EQ / Lighting / 7.1 settings for all UniversalHeadset devices
            for dev_id, hdev in self.manager.list_devices().items():
                if isinstance(hdev, UniversalHeadset):
                    hs = self.config.get_headset_settings(dev_id)
                    if isinstance(hs.get("eq"), list) and len(hs["eq"]) == 10:
                        hdev._eq_gains = [max(-12, min(12, int(v))) for v in hs["eq"]]
                    if isinstance(hs.get("lighting"), dict):
                        hdev._lighting.update(hs["lighting"])
                    if "surround_71" in hs:
                        hdev._surround_71 = bool(hs["surround_71"])
                    if "sidetone" in hs:
                        hdev._last_sidetone = int(hs["sidetone"])
                    if "inactive_min" in hs:
                        hdev._last_inactive_min = int(hs["inactive_min"])

    def current_devices(self) -> list[dict[str, Any]]:
        with self.manager.device_lock:
            return [dev.get_info().to_dict() for dev in self.manager.list_devices().values()]

    def scan_devices(self, reset_hidden: bool = False) -> list[dict[str, Any]]:
        with self.manager.device_lock:
            found = self.manager.scan(reset_hidden=bool(reset_hidden))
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
                except Exception:
                    continue
            return result

    def get_overview_state(self) -> dict[str, Any]:
        """Single fast dynamic snapshot for Command Overview & Flyout across ALL connected devices."""
        with self.manager.device_lock:
            cfg = self.config.get_all()
            master_audio = self.get_master_audio()
            devices_summary: list[dict[str, Any]] = []
            any_win_lock = self.global_win_blocker.enabled

            for dev_id, dev in self.manager.list_devices().items():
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
                    if isinstance(dev, (LogitechG733, UniversalHeadset)):
                        item["battery"] = dev.get_battery()
                        aud = dev.audio.get_audio_state()
                        if aud.get("matched_endpoint"):
                            item["stats"].append({"label": "Ses", "value": f"{aud['output_volume']}%"})
                        if aud.get("mic_matched_endpoint"):
                            value = "Kapalı" if aud["mic_muted"] else f"{aud['mic_volume']}%"
                            item["stats"].append({"label": "Mikrofon", "value": value})
                    elif isinstance(dev, WraithW1):
                        live = dev.read_status_report()
                        item["battery"] = {
                            "available": bool(live.get("battery_available")),
                            "percent": live.get("battery_percent"),
                            "charging": bool(live.get("charging")),
                        }
                        if live.get("polling_hz"):
                            item["stats"].append({"label": "Polling", "value": f"{live['polling_hz']} Hz"})
                        if live.get("active_dpi"):
                            item["stats"].append({"label": "DPI", "value": str(live["active_dpi"])})
                    elif info.category == "keyboard":
                        item["stats"] = [{"label": "Win Kilidi", "value": "Kilitli" if any_win_lock else "Açık"}]
                    elif isinstance(dev, (LogitechGMouse, CompxMouse, AsusRogMouse)):
                        st = dev.get_state()
                        item["battery"] = st.get("battery", item["battery"])
                        item["hw_write_verified"] = st.get("hw_write_verified", True)
                        if "polling_rate" in info.capabilities and st.get("polling_hz"):
                            item["stats"].append({"label": "Polling", "value": f"{st['polling_hz']} Hz"})
                        if "dpi" in info.capabilities and st.get("dpi"):
                            item["stats"].append({"label": "DPI", "value": str(st["dpi"])})
                    elif isinstance(dev, UniversalGamepad):
                        st = dev.get_state()
                        item["battery"] = st.get("battery", item["battery"])
                        item["stats"] = [{"label": "Tip", "value": info.brand}]
                    elif isinstance(dev, GenericUSBDevice):
                        item["stats"] = [{"label": "Durum", "value": "Bağlı"}]
                except Exception:
                    pass
                devices_summary.append(item)

            active_pid = cfg["app"].get("active_profile_id", "default")
            profiles = cfg.get("profiles", [])
            active_profile = next((p for p in profiles if p["id"] == active_pid), None)

            return {
                "devices_summary": devices_summary,
                "master_audio": master_audio,
                "win_key_lock": any_win_lock,
                "profiles": profiles,
                "active_profile_id": active_pid,
                "active_profile_name": active_profile["name"] if active_profile else "Varsayılan",
                "game_status": self.monitor.get_game_status(),
            }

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
            if device_id == "logitech-g733":
                saved = self.config.get_all()["g733"]
                state["sync_zones"] = bool(saved.get("sync_zones", False))
                state["colorway"] = saved.get("colorway", "white")
            return state

    # --- Settings & Automation ---
    def get_settings(self) -> dict[str, Any]:
        return self.config.get_all()

    def set_app_setting(self, key: str, value: Any) -> dict[str, Any]:
        res = self.config.set_app_setting(key, value)
        if key == "hotkeys_enabled" and self.hotkeys:
            errors = self.hotkeys.reload()
            if errors:
                return {"ok": False, "error": ", ".join(errors.values())}
        if key == "tray_battery_icons" and callable(self.on_tray_battery_toggle):
            self.on_tray_battery_toggle(bool(value))
        return res

    # --- Flyout helpers ---
    def open_main_from_flyout(self) -> dict[str, Any]:
        if callable(self.on_open_main):
            self.on_open_main()
        return {"ok": True}

    def hide_flyout(self) -> dict[str, Any]:
        if callable(self.on_hide_flyout):
            self.on_hide_flyout()
        return {"ok": True}

    # --- Per-App & Master Audio Mixer ---
    def get_master_audio(self) -> dict[str, Any]:
        try:
            return get_default_audio_state()
        except Exception:
            return {"output_volume": 50, "output_muted": False, "mic_volume": 80, "mic_muted": False}

    def set_master_volume(self, percent: int) -> dict[str, Any]:
        return set_default_output_volume(percent)

    def set_master_mute(self, muted: bool) -> dict[str, Any]:
        return set_default_output_mute(muted)

    def set_master_mic_volume(self, percent: int) -> dict[str, Any]:
        return set_default_mic_volume(percent)

    def set_master_mic_mute(self, muted: bool) -> dict[str, Any]:
        return set_default_mic_mute(muted)

    def get_audio_endpoints(self) -> dict[str, Any]:
        try:
            return list_audio_endpoints()
        except Exception:
            return {"outputs": [], "inputs": [], "default_output_id": "", "default_output_name": "", "default_input_id": "", "default_input_name": ""}

    def get_mixer_snapshot(self) -> dict[str, Any]:
        try:
            return get_mixer_snapshot()
        except Exception:
            return {
                "master": {"output_volume": 50, "output_muted": False, "mic_volume": 80, "mic_muted": False},
                "sessions": [],
                "endpoints": {"outputs": [], "inputs": [], "default_output_id": "", "default_output_name": "", "default_input_id": "", "default_input_name": ""},
            }

    def set_default_audio_device(self, device_id: str) -> dict[str, Any]:
        return set_default_audio_endpoint(device_id)

    def get_audio_mixer(self) -> list[dict[str, Any]]:
        try:
            return get_app_audio_sessions()
        except Exception:
            return []

    def set_app_volume(self, process_name: str, percent: int) -> dict[str, Any]:
        return set_app_audio_volume(process_name, percent)

    def set_app_mute(self, process_name: str, muted: bool) -> dict[str, Any]:
        return set_app_audio_mute(process_name, muted)

    # --- Profile Export / Import ---
    def export_profile_json(self, profile_id: str) -> dict[str, Any]:
        p = self.config.get_profile(profile_id)
        if not p:
            return {"ok": False, "error": "Profil bulunamadı"}
        return {"ok": True, "json": json.dumps(p, indent=2, ensure_ascii=False)}

    def import_profile_json(self, raw_json: str) -> dict[str, Any]:
        try:
            if not isinstance(raw_json, str) or len(raw_json) > 65536:
                return {"ok": False, "error": "Geçersiz profil JSON formatı"}
            data = self.config.import_profile(json.loads(raw_json))
            return {"ok": True, "profile": data}
        except Exception as exc:
            return {"ok": False, "error": f"JSON okunamadı: {exc}"}

    # --- Live Device Catalog Updater ---
    def get_catalog_info(self) -> dict[str, Any]:
        info = load_effective_catalog()
        return {
            "app_version": APP_VERSION,
            "catalog_version": info.get("version", 1),
            "catalog_source": info.get("source", "bundled"),
            "device_count": len(info.get("devices", [])),
            "catalog_url": self.config.get_all()["app"].get("catalog_url", ""),
        }

    def update_live_catalog(self, url: str) -> dict[str, Any]:
        res = update_catalog_from_url(url)
        if res.get("ok"):
            self.config.set_app_setting("catalog_url", url.strip())
            self.manager.scan()
        return res

    # --- GitHub Releases Self-Updater ---
    def check_app_update(self, repo: str | None = None) -> dict[str, Any]:
        result = check_for_updates(DEFAULT_GITHUB_REPO if repo is None else repo)
        self._release = dict(result) if result.get("update_available") else {}
        return result

    def start_app_update(
        self,
        setup_url: str | None = None,
        zip_url: str | None = None,
        latest_version: str = "",
        sha256_setup: str | None = None,
        sha256_zip: str | None = None,
    ) -> dict[str, Any]:
        release = getattr(self, "_release", {})
        if not release or any(release.get(key) != value for key, value in (
            ("setup_url", setup_url), ("download_url", zip_url), ("latest_version", latest_version),
            ("sha256_setup", sha256_setup), ("sha256_zip", sha256_zip),
        )):
            return {"ok": False, "error": "GitHub / SHA-256"}
        return update_session.start(
            setup_url=setup_url,
            zip_url=zip_url,
            latest_version=latest_version,
            sha256_setup=sha256_setup,
            sha256_zip=sha256_zip,
            on_ready_to_quit=self.on_quit_app,
        )

    def get_update_progress(self) -> dict[str, Any]:
        return update_session.get_progress()

    def consume_just_updated(self) -> dict[str, Any] | None:
        return consume_just_updated_marker()

    def install_app_update(self, download_url: str) -> dict[str, Any]:
        return download_and_launch_updater(download_url, self.on_quit_app)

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

    # --- Unified Profiles ---
    def get_profiles_state(self) -> dict[str, Any]:
        cfg = self.config.get_all()
        return {
            "profiles": cfg.get("profiles", []),
            "active_profile_id": cfg["app"].get("active_profile_id", "default"),
            "auto_game_profiles": bool(cfg["app"].get("auto_game_profiles", True)),
            "game_status": self.monitor.get_game_status(),
        }

    def apply_profile(self, profile_id: str) -> dict[str, Any]:
        return self.profiles.apply_profile(profile_id)

    def list_installed_apps(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        try:
            return list_installed_apps(force_refresh=bool(force_refresh))
        except Exception:
            return []

    def create_profile(
        self, name: str, icon: str, exe_triggers: str, polling_hz: int, win_key_lock: bool
    ) -> dict[str, Any]:
        return self.profiles.create_profile_from_current(
            name=name,
            icon=icon,
            exe_triggers_raw=exe_triggers,
            polling_hz=polling_hz,
            win_key_lock=win_key_lock,
        )

    def update_profile(self, profile_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        return self.profiles.update_profile(profile_id, updates)

    def delete_profile(self, profile_id: str) -> dict[str, Any]:
        ok = self.config.delete_profile(profile_id)
        return {"ok": ok}

    # --- Unknown Device Discovery, Manual Add & Developer Probe ---
    def discover_unknown_devices(self) -> list[dict[str, Any]]:
        return self.manager.discover_unknown_devices()

    def probe_usb_device(self, vid_hex: str, pid_hex: str) -> dict[str, Any]:
        try:
            vid = int(str(vid_hex), 16)
            pid = int(str(pid_hex), 16)
            return probe_usb_protocol(vid, pid)
        except Exception as exc:
            return {"connected": False, "error": str(exc)}

    def add_manual_device(
        self, vid_hex: str, pid_hex: str, name: str, brand: str, category: str, protocol: str = "generic"
    ) -> dict[str, Any]:
        with self.manager.device_lock:
            import re
            clean_name = (name or "").strip() or f"USB Cihaz ({vid_hex}:{pid_hex})"
            slug = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-") or "usb-device"
            entry = {
                "id": f"custom-{slug}-{str(pid_hex).replace('0x', '').lower()}",
                "name": clean_name,
                "brand": (brand or "USB").strip(),
                "category": category if category in ("headset", "mouse", "keyboard", "other") else "other",
                "vid": str(vid_hex),
                "pid": str(pid_hex),
                "protocol": protocol or "generic",
            }
            self.config.add_custom_device(entry)
            try:
                self.config.unhide_device_pair(int(str(vid_hex), 16), int(str(pid_hex), 16))
            except Exception:
                pass
            self.manager.scan()
            return {"ok": True, "device": entry}

    def remove_manual_device(self, device_id: str) -> dict[str, Any]:
        return self.remove_or_hide_device(device_id)

    def remove_or_hide_device(self, device_id: str) -> dict[str, Any]:
        """Remove a manually added device or hide an auto-detected device until next full rescan."""
        with self.manager.device_lock:
            removed_manual = self.config.remove_custom_device(device_id)
            dev = self.manager.get(device_id)
            hid_auto = False
            if dev is not None and not removed_manual:
                try:
                    info = dev.get_info()
                    self.config.hide_device_pair(info.vendor_id, info.product_id)
                    hid_auto = True
                except Exception:
                    pass
            found = self.manager.scan(reset_hidden=False)
            self._hydrate_g733_from_config()
            return {"ok": bool(removed_manual or hid_auto), "devices": found}

    def get_hotkeys_info(self) -> list[dict[str, str]]:
        errors = self.hotkeys.errors if self.hotkeys else {}
        return [dict(binding, error=errors.get(binding["action"])) for binding in self.config.get_hotkeys()]

    def _reload_hotkeys(self, updated, previous, action=None):
        errors = self.hotkeys.reload() if self.hotkeys else {}
        if action:
            errors = {k: v for k, v in errors.items() if k in (action, "system")}
        if errors:
            self.config.set_app_setting("hotkeys", previous)
            self.hotkeys.reload()
            return {"ok": False, "error": ", ".join(errors.values())}
        return {"ok": True, "hotkeys": updated}

    def set_hotkey_binding(self, action: str, combo: str) -> dict[str, Any]:
        if not parse_combo(combo):
            return {"ok": False, "error": "Geçersiz tuş kombinasyonu (en az Ctrl/Alt/Shift + tuş veya F1-F12 olmalı)"}
        previous = self.config.get_hotkeys()
        updated = self.config.set_hotkey(action, combo)
        return self._reload_hotkeys(updated, previous, action)

    def set_hotkey_enabled(self, action: str, enabled: bool) -> dict[str, Any]:
        previous = self.config.get_hotkeys()
        updated = self.config.set_hotkey_enabled(action, bool(enabled))
        return self._reload_hotkeys(updated, previous, action)

    def reset_hotkey_bindings(self) -> dict[str, Any]:
        previous = self.config.get_hotkeys()
        updated = self.config.reset_hotkeys()
        return self._reload_hotkeys(updated, previous)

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
                return dev.set_mic_led_brightness(int(value))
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
            return dev.set_lightbar(color_hex)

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

    # --- Mouse Macros ---
    def get_macros(self) -> list[dict[str, Any]]:
        return self.config.get_macros()

    def save_macro(self, macro: dict[str, Any]) -> dict[str, Any]:
        import time as _t
        name = str(macro.get("name") or "").strip()
        if not name:
            return {"ok": False, "error": "Makro adı boş olamaz"}
        steps = macro.get("steps") or []
        if not isinstance(steps, list) or not steps:
            return {"ok": False, "error": "En az 1 makro adımı ekleyin"}
        entry = {
            "id": str(macro.get("id") or f"macro-{int(_t.time() * 1000) % 1000000}"),
            "name": name[:48],
            "trigger": macro.get("trigger") if macro.get("trigger") in ("mouse_x1", "mouse_x2", "mouse_middle") else "mouse_x2",
            "enabled": bool(macro.get("enabled", True)),
            "repeat": max(1, min(20, int(macro.get("repeat", 1)))),
            "block_original": bool(macro.get("block_original", True)),
            "steps": steps[:50],
        }
        self.config.upsert_macro(entry)
        if entry["enabled"]:
            self.config.set_macro_enabled(entry["id"], True)
        if self.macro_engine is not None:
            self.macro_engine.reload()
        return {"ok": True, "macro": entry, "macros": self.config.get_macros()}

    def toggle_macro(self, macro_id: str, enabled: bool) -> dict[str, Any]:
        macros = self.config.set_macro_enabled(macro_id, bool(enabled))
        if self.macro_engine is not None:
            self.macro_engine.reload()
        return {"ok": True, "macros": macros}

    def delete_macro(self, macro_id: str) -> dict[str, Any]:
        ok = self.config.delete_macro(macro_id)
        if self.macro_engine is not None:
            self.macro_engine.reload()
        return {"ok": ok, "macros": self.config.get_macros()}

    def test_macro(self, macro_id: str) -> dict[str, Any]:
        if self.macro_engine is None:
            return {"ok": False, "error": "Makro motoru hazır değil"}
        return self.macro_engine.test_macro(macro_id)

    # --- System helpers ---
    def open_url(self, url: str) -> dict[str, Any]:
        if url == "ms-settings:sound":
            os.startfile(url)
            return {"ok": True}
        if url.startswith("https://"):
            webbrowser.open(url)
            return {"ok": True}
        return {"ok": False, "error": "Unsupported URL"}


def _acquire_single_instance_mutex():
    """Ensure only one Perixis instance runs at a time; focus existing window if already open."""
    kernel32 = ctypes.windll.kernel32
    user32 = ctypes.windll.user32
    mutex = kernel32.CreateMutexW(None, False, "Local\\Perixis_SingleInstance_Mutex_v1")
    ERROR_ALREADY_EXISTS = 183
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        hwnd = user32.FindWindowW(None, "Perixis")
        if hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
        return None
    return mutex


def main() -> None:
    _instance_mutex = _acquire_single_instance_mutex()
    if _instance_mutex is None:
        return
    start_minimized = "--minimized" in sys.argv
    config = ConfigManager()
    manager = DeviceManager(config=config)
    manager.scan()

    quitting = {"value": False}
    tray_icon_holder: dict[str, pystray.Icon | None] = {"icon": None}

    def update_tray_tooltip(title: str) -> None:
        icon = tray_icon_holder.get("icon")
        if icon is not None:
            try:
                icon.title = title
            except Exception:
                pass

    def send_tray_notification(title: str, message: str) -> None:
        icon = tray_icon_holder.get("icon")
        if icon is not None:
            try:
                icon.notify(message, title)
            except Exception:
                pass

    global_win_blocker = GLOBAL_WIN_BLOCKER
    profiles = ProfileEngine(manager=manager, config=config, global_win_blocker=global_win_blocker)

    # Dynamic live taskbar battery icons for ALL connected wireless devices
    battery_icons: dict[str, BatteryTrayIcon] = {}
    battery_icons_enabled = {"value": bool(config.get_all()["app"].get("tray_battery_icons", True))}

    def sync_battery_icons_enabled(enabled: bool) -> None:
        battery_icons_enabled["value"] = bool(enabled)
        if not enabled:
            for b_icon in list(battery_icons.values()):
                try:
                    b_icon.stop()
                except Exception:
                    pass
            battery_icons.clear()
        else:
            on_batteries_update(monitor.latest_batteries)

    def on_batteries_update(batteries: list[dict[str, Any]]) -> None:
        if not battery_icons_enabled["value"]:
            return
        active_ids: set[str] = set()
        for b in batteries:
            dev_id = b.get("id")
            if not dev_id or not b.get("available") or b.get("percent") is None:
                continue
            active_ids.add(dev_id)
            if dev_id not in battery_icons:
                icon = BatteryTrayIcon(
                    f"Perixis-Bat-{dev_id}",
                    b.get("name", dev_id),
                    show_window,
                    category=b.get("category", ""),
                )
                icon.start(int(b["percent"]), bool(b.get("charging")))
                battery_icons[dev_id] = icon
            battery_icons[dev_id].update(int(b["percent"]), bool(b.get("charging")))
        # Stop icons for devices that went offline
        for stale_id in list(battery_icons.keys()):
            if stale_id not in active_ids:
                try:
                    battery_icons[stale_id].stop()
                except Exception:
                    pass
                del battery_icons[stale_id]

    monitor = BackgroundMonitor(
        manager=manager,
        config=config,
        profiles=profiles,
        on_tray_update=update_tray_tooltip,
        on_notify=send_tray_notification,
        on_batteries_update=on_batteries_update,
        battery_interval_sec=30,
        game_interval_sec=8,
    )
    api = GearHubAPI(manager, config, profiles, monitor)

    saved_theme = str(config.get_all().get("app", {}).get("theme") or "dark")
    win_bg = "#f4f5f7" if saved_theme == "light" else "#06070a"

    window = webview.create_window(
        title="Perixis",
        url=UI_PATH.as_uri(),
        js_api=api,
        width=1160,
        height=760,
        min_size=(940, 640),
        background_color=win_bg,
        hidden=start_minimized,
    )

    # Bottom-right mini flyout popover opened on left-click of the tray icon
    sw = ctypes.windll.user32.GetSystemMetrics(0)
    sh = ctypes.windll.user32.GetSystemMetrics(1)
    fly_w, fly_h = 340, 440
    flyout_visible = {"value": False}
    flyout_window = webview.create_window(
        title="Perixis Hızlı Kontrol",
        url=FLYOUT_PATH.as_uri(),
        js_api=api,
        width=fly_w,
        height=fly_h,
        x=max(20, sw - fly_w - 18),
        y=max(20, sh - fly_h - 62),
        resizable=False,
        frameless=True,
        on_top=True,
        background_color="#06070a",
        hidden=True,
    )

    def on_closing():
        if quitting["value"]:
            return True
        window.hide()
        return False

    def on_flyout_closing():
        if quitting["value"]:
            return True
        flyout_visible["value"] = False
        flyout_window.hide()
        return False

    window.events.closing += on_closing
    flyout_window.events.closing += on_flyout_closing

    def hide_flyout():
        flyout_visible["value"] = False
        try:
            flyout_window.hide()
        except Exception:
            pass

    def toggle_flyout(_icon=None, _item=None):
        if flyout_visible["value"]:
            hide_flyout()
        else:
            flyout_visible["value"] = True
            try:
                flyout_window.show()
                flyout_window.evaluate_js("if (window.refreshFlyout) window.refreshFlyout();")
            except Exception:
                pass

    def show_window(_icon=None, _item=None):
        hide_flyout()
        window.show()
        window.restore()

    api.on_tray_battery_toggle = sync_battery_icons_enabled
    api.on_open_main = show_window
    api.on_hide_flyout = hide_flyout
    api.on_quit_app = lambda: quit_app(tray_icon_holder.get("icon"))

    def reapply_from_tray(_icon=None, _item=None):
        monitor.apply_g733_saved_settings()

    def on_audio_device_event():
        try:
            window.evaluate_js("if (window.onAudioDevicesChanged) window.onAudioDevicesChanged();")
        except Exception:
            pass

    audio_watcher = AudioEndpointWatcher(on_change=on_audio_device_event)
    audio_watcher.start()

    def stop_services():
        macro_engine.stop()
        hotkeys.stop()
        audio_watcher.stop()
        monitor.stop()
        global_win_blocker.close()
        sync_battery_icons_enabled(False)
        manager.close_all()
        _AUDIO_STA.stop()

    def quit_app(icon=None, _item=None):
        quitting["value"] = True
        stop_services()
        if icon is not None:
            icon.stop()
        try:
            flyout_window.destroy()
        except Exception:
            pass
        window.destroy()

    def make_profile_action(pid: str):
        return lambda _icon=None, _item=None: profiles.apply_profile(pid)

    def _is_en() -> bool:
        return str(config.get_all().get("app", {}).get("language") or "tr") == "en"

    def _tray_prof_label(p: dict[str, Any]) -> str:
        pid = p.get("id", "")
        if _is_en():
            en_names = {
                "default": "Default (Desktop)",
                "fps": "FPS Mode",
                "music": "Music & Cinema",
                "night": "Night Mode (Lights Off)",
            }
            name = en_names.get(pid, p.get("name", pid))
        else:
            name = p.get("name", pid)
        return f"{p.get('icon', '⚡')} {name}"

    def run_tray():
        profile_items = [
            pystray.MenuItem(
                (lambda _item, prof=p: _tray_prof_label(prof)),
                make_profile_action(p["id"]),
            )
            for p in config.get_profiles()
        ]
        # Left-click triggers default=True (Quick Control); Right-click dynamically reflects TR/EN
        menu_items = [
            pystray.MenuItem(lambda _: "Quick Control" if _is_en() else "Hızlı Pencere", toggle_flyout, default=True),
            pystray.MenuItem(lambda _: "Open Perixis" if _is_en() else "Perixis'i Aç", show_window),
            pystray.MenuItem(lambda _: "Profiles" if _is_en() else "Profiller", pystray.Menu(*profile_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda _: "Quit" if _is_en() else "Çıkış", quit_app),
        ]
        menu = pystray.Menu(*menu_items)
        icon = GuidTrayIcon("Perixis", _create_tray_icon_image(), "Perixis", menu, guid_key="Perixis-Main")
        tray_icon_holder["icon"] = icon
        icon.run()

    def handle_hotkey(action: str) -> None:
        show_osd = bool(config.get_all()["app"].get("osd_notifications", False))
        en = _is_en()
        if action.startswith("profile:"):
            pid = action.split(":", 1)[1]
            res = profiles.apply_profile(pid)
            if res.get("ok") and show_osd:
                pname = _tray_prof_label(res["profile"]).split(" ", 1)[-1]
                send_tray_notification(
                    "Perixis Hotkey" if en else "Perixis Kısayol",
                    f"{pname} activated." if en else f"{pname} aktif edildi.",
                )
        elif action == "mic_toggle":
            try:
                st = get_default_audio_state()
                nxt = not bool(st.get("mic_muted"))
                set_default_mic_mute(nxt)
                if show_osd:
                    send_tray_notification(
                        "Perixis Microphone" if en else "Perixis Mikrofon",
                        ("Microphone muted." if nxt else "Microphone unmuted.") if en else ("Mikrofon susturuldu." if nxt else "Mikrofon açıldı."),
                    )
            except Exception:
                pass

    hotkeys = GlobalHotkeyManager(
        on_trigger=handle_hotkey,
        is_enabled=lambda: bool(config.get_all()["app"].get("hotkeys_enabled", True)),
        get_bindings=config.get_hotkeys,
    )
    api.hotkeys = hotkeys

    macro_engine = MouseMacroEngine(config)
    api.macro_engine = macro_engine

    tray_thread = threading.Thread(target=run_tray, daemon=True)
    tray_thread.start()
    if config.get_all()["app"].get("tray_battery_icons", True):
        sync_battery_icons_enabled(True)
    monitor.start()
    hotkeys.start()
    macro_engine.start()

    try:
        webview.start(debug=False)
    finally:
        if not quitting["value"]:
            stop_services()
        if tray_icon_holder["icon"] is not None:
            try:
                tray_icon_holder["icon"].stop()
            except Exception:
                pass
        if tray_thread is not threading.current_thread():
            tray_thread.join(timeout=1.0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        log_dir = Path(os.environ.get("APPDATA", Path.home())) / "Perixis"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "crash.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
