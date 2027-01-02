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
from core import backup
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
from core.device_controls import DeviceControls
from core.device_views import DeviceViews
from core.flyout import TrayFlyout
from core.webview_memory import follow_visibility
from core.hotkeys import GlobalHotkeyManager, parse_combo
from core.macro_engine import MouseMacroEngine, combo_keys
from core.monitor import BackgroundMonitor, profile_triggers
from core.profiles import ProfileEngine
from core.scanner import DeviceManager
from core.updater import (
    DEFAULT_GITHUB_REPO,
    check_for_updates,
    consume_just_updated_marker,
    download_and_launch_updater,
    update_session,
)
from devices.generic.keyboard import GLOBAL_WIN_BLOCKER
from devices.generic.usb import probe_usb_protocol
from devices.categories.headset import UniversalHeadset

if getattr(sys, "frozen", False):
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    BASE_DIR = Path(__file__).resolve().parent
UI_PATH = BASE_DIR / "ui" / "index.html"
FLYOUT_PATH = BASE_DIR / "ui" / "flyout.html"
PRODUCT_FILES = {
    "assets/" + path.name: f"{APP_VERSION}-{path.stat().st_mtime_ns}"
    for path in (UI_PATH.parent / "assets").glob("*.jpg")
}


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


class GearHubAPI(DeviceViews, DeviceControls):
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

    def _hydrate_g733_from_config(self, changed: set[str] | None = None) -> None:
        with self.manager.device_lock:
            dev = self._get_g733()
            if dev and (changed is None or "logitech-g733" in changed):
                saved = self.config.get_all()["g733"]
                for zone in (0, 1):
                    z = saved["rgb"].get(str(zone))
                    if isinstance(z, dict):
                        dev._last_rgb[zone] = dict(z)
                dev._last_sidetone = int(saved.get("sidetone", 0))
            # Hydrate persisted EQ / Lighting / 7.1 settings for all UniversalHeadset devices
            for dev_id, hdev in self.manager.list_devices().items():
                if isinstance(hdev, UniversalHeadset) and (changed is None or dev_id in changed):
                    hs = self.config.get_headset_settings(dev_id)
                    if isinstance(hs.get("eq"), list) and len(hs["eq"]) == 10:
                        hdev._eq_gains = [max(-12, min(12, int(v))) for v in hs["eq"]]
                    if isinstance(hs.get("lighting"), dict):
                        hdev._lighting.update(hs["lighting"])
                    if "surround_71" in hs:
                        hdev._surround_71 = bool(hs["surround_71"])
                    if "sidetone" in hs:
                        hdev._last_sidetone = int(hs["sidetone"])
                    if type(hs.get("mic_led")) is int and 0 <= hs["mic_led"] <= 3:
                        hdev._last_mic_led = hs["mic_led"]
                    if "inactive_min" in hs:
                        hdev._last_inactive_min = int(hs["inactive_min"])

    # --- Settings & Automation ---
    def backup_settings(self, restore: bool = False):
        """Only a native file picker can supply a backup path."""
        reading = False
        try:
            window = webview.windows[0]
            dialogs = getattr(webview, "FileDialog", None)
            directory = self.config.path.parent / "backups"
            paths = window.create_file_dialog(
                getattr(dialogs, "OPEN", 10) if restore else getattr(dialogs, "SAVE", 30),
                directory=str(directory) if restore and directory.exists() else "",
                save_filename="" if restore else f"Perixis-{APP_VERSION}.perixis",
                file_types=("Perixis (*.perixis)",))
            if not paths:
                return {"ok": False, "cancelled": True}
            path = Path(paths[0])
            if not restore:
                if not path.suffix:
                    path = path.with_suffix(".perixis")
                    if path.exists():
                        return {"ok": False}
                if path.suffix.lower() != ".perixis":
                    return {"ok": False}
                backup.export_settings(self.config, path)
                return {"ok": True}
            reading = True
            data = backup.read_settings(path)
            reading = False
            english = self.config.get_all()["app"]["language"] == "en"
            message = ("Replace your settings, including macros and shortcuts? Only restore trusted backups. "
                       "A copy of your current settings will be saved." if english else
                       "Makrolar ve kısayollar dahil mevcut ayarların değiştirilsin mi? Yalnızca güvendiğin "
                       "yedekleri yükle. Şu anki ayarlarının bir kopyası saklanacak.")
            if not window.create_confirmation_dialog("Perixis", message):
                return {"ok": False, "cancelled": True}
            with self.manager.device_lock:
                self.profiles.end_temporary()
                backup.restore_settings(self.config, data)
        except Exception as exc:
            return backup.failure(exc, reading=reading)
        try:
            self.scan_devices()
            if self.macro_engine:
                self.macro_engine.reload()
            if self.on_tray_battery_toggle:
                self.on_tray_battery_toggle(data["app"]["tray_battery_icons"])
            if self.hotkeys and self.hotkeys.reload():
                return {"ok": True, "restart": True}
        except Exception:
            return {"ok": True, "restart": True}
        return {"ok": True}

    def battery_history(self):
        return self.monitor.history.summary()

    def apply_lighting(self, scene):
        with self.manager.device_lock:
            if self.profiles.temporary_id:
                return {"ok": False, "temporary": True}
            if not isinstance(scene, dict) or (scene.get("sleep") and not self.monitor.display.handle.value):
                return {"ok": False}
            return self.profiles.lighting.apply(scene)

    def set_battery_rule(self, device_id: str, threshold: int | None, full: bool):
        if type(full) is not bool or (threshold is not None and
                (type(threshold) is not int or threshold not in (0, 5, 10, 15, 20, 25, 30))):
            return {"ok": False}
        if not any(d["id"] == device_id for d in self.battery_history()):
            return {"ok": False}
        with self.manager.device_lock:
            rules = self.config.get_all()["app"].get("battery_rules", {})
            rule = {"full": full}
            if threshold is not None:
                rule["threshold"] = threshold
            rules[device_id] = rule
            return self.config.set_app_setting("battery_rules", rules)

    def get_settings(self) -> dict[str, Any]:
        return {**self.config.get_all(), "product_files": PRODUCT_FILES}

    def set_app_setting(self, key: str, value: Any) -> dict[str, Any]:
        if key in ("lighting_sync", "lightbars"):
            return {"ok": False}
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
        try:
            backup.safety_copy(self.config, "update")
        except Exception as exc:
            return backup.failure(exc)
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
        try:
            backup.safety_copy(self.config, "update")
        except Exception as exc:
            return backup.failure(exc)
        return download_and_launch_updater(download_url, self.on_quit_app)

    # --- Unified Profiles ---
    def get_profiles_state(self) -> dict[str, Any]:
        cfg = self.config.get_all()
        return {
            "profiles": cfg.get("profiles", []),
            "active_profile_id": self.profiles.temporary_id or cfg["app"].get("active_profile_id", "default"),
            "auto_game_profiles": bool(cfg["app"].get("auto_game_profiles", True)),
            "prefer_foreground": cfg["app"].get("prefer_foreground") is True,
            "game_status": self.monitor.get_game_status(),
            "trigger_conflicts": profile_triggers(cfg.get("profiles", []))[1],
        }

    def preview_profile(self, profile_id: str) -> dict[str, Any]:
        return self.profiles.preview(profile_id)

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
    def get_hidden_devices(self) -> list[dict[str, Any]]:
        return self.manager.hidden_devices()

    def restore_hidden_device(self, vid: int, pid: int) -> list[dict[str, Any]]:
        with self.manager.device_lock:
            if (vid, pid) in self.config.get_hidden_device_pairs():
                self.config.unhide_device_pair(vid, pid)
                return self.scan_devices()
            return self.current_devices()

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
        """Remove a manually added device or hide an auto-detected device until explicitly restored."""
        with self.manager.device_lock:
            removed_manual = self.config.remove_custom_device(device_id)
            dev = self.manager.get(device_id)
            hid_auto = False
            if dev is not None and not removed_manual:
                try:
                    info = dev.get_info()
                    pair = (info.vendor_id, info.product_id)
                    self.config.hide_device_pair(*pair, name=info.name, native=pair in self.manager.native_names)
                    hid_auto = True
                except Exception:
                    pass
            found = self.manager.scan()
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

    # --- Mouse Macros ---
    def get_macros(self) -> list[dict[str, Any]]:
        return self.config.get_macros()

    def save_macro(self, macro: dict[str, Any]) -> dict[str, Any]:
        from uuid import uuid4
        if not isinstance(macro, dict):
            return {"ok": False, "error": "INVALID_MACRO"}
        entry = {
            "id": macro.get("id") or f"macro-{uuid4().hex}",
            "name": macro.get("name"),
            "trigger": macro.get("trigger"),
            "enabled": macro.get("enabled", True),
            "repeat": macro.get("repeat", 1),
            "block_original": macro.get("block_original", True),
            "steps": macro.get("steps"),
        }
        try:
            backup.require(backup.text(entry["id"]) and backup.text(entry["name"], 48) and entry["name"].strip())
            backup.check_macro(entry)
            if any(step["type"] == "key" and not combo_keys(step["value"]) for step in entry["steps"]):
                return {"ok": False, "error": "INVALID_SHORTCUT"}
        except (TypeError, ValueError, KeyError):
            return {"ok": False, "error": "INVALID_MACRO"}
        entry["name"] = entry["name"].strip()
        self.config.upsert_macro(entry)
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
    quitting = {"value": False}
    window = None

    def publish_w1_status(status):
        if window and not quitting["value"] and window.events.loaded.is_set():
            window.run_js(f"window.onW1Status?.({json.dumps(status)})")

    manager.on_w1_status = publish_w1_status
    manager.scan()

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
            update_battery_icons(monitor.latest_batteries)

    def on_batteries_update(batteries: list[dict[str, Any]]) -> None:
        # Publish only after releasing device_lock. The view diffs against its
        # current values, including any newer reads from device/editor actions.
        snapshot = {
            b["id"]: {key: b.get(key) for key in ("available", "percent", "charging", "voltage_mv", "remaining_min", "level", "wired", "wireless_receiver", "last_percent")}
            for b in batteries
        }
        script = f"window.onBatterySnapshot?.({json.dumps(snapshot)})"
        try:
            if window.events.loaded.is_set():
                window.evaluate_js(script)
            flyout.publish(script)
        except Exception:
            pass  # A WebView may be closing.
        update_battery_icons(batteries)

    def update_battery_icons(batteries: list[dict[str, Any]]) -> None:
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

    def on_connections(changed: set[str]) -> None:
        if quitting["value"]:
            return
        api._hydrate_g733_from_config(changed)
        if window.events.loaded.is_set():
            payload = json.dumps({"changed": sorted(changed), "devices": api.current_devices()})
            window.run_js(f"window.onConnectionsChanged?.({payload})")
        flyout.publish("void window.refreshFlyout?.()")

    def on_game_change(status):
        if not quitting["value"] and window.events.loaded.is_set():
            active = profiles.temporary_id or config.get_all()["app"].get("active_profile_id", "default")
            data = json.dumps({**status, "active_id": active})
            window.run_js(f"window.onGameChange?.({data})")
            flyout.publish("void window.refreshFlyout?.()")

    monitor = BackgroundMonitor(
        manager=manager,
        config=config,
        profiles=profiles,
        on_tray_update=update_tray_tooltip,
        on_notify=send_tray_notification,
        on_batteries_update=on_batteries_update,
        on_connections=on_connections,
        on_game_change=on_game_change,
        battery_interval_sec=20,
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

    follow_visibility(window)

    def create_flyout():
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        fly_w, fly_h = 340, 440
        return webview.create_window(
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

    flyout = TrayFlyout(create_flyout)

    def on_closing():
        if quitting["value"]:
            return True
        window.hide()
        return False

    window.events.closing += on_closing

    def toggle_flyout(_icon=None, _item=None):
        if window.events.shown.is_set():
            flyout.toggle()

    def show_window(_icon=None, _item=None):
        flyout.hide()
        window.show()
        window.restore()

    api.on_tray_battery_toggle = sync_battery_icons_enabled
    api.on_open_main = show_window
    api.on_hide_flyout = flyout.hide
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
        flyout.stop()
        macro_engine.stop()
        hotkeys.stop()
        audio_watcher.stop()
        monitor.stop()
        profiles.end_temporary()
        global_win_blocker.close()
        sync_battery_icons_enabled(False)
        manager.close_all()
        _AUDIO_STA.stop()

    def quit_app(icon=None, _item=None):
        quitting["value"] = True
        stop_services()
        if icon is not None:
            icon.stop()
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
        icon = GuidTrayIcon("Perixis", _create_tray_icon_image(), "Perixis", menu, guid_key="Perixis-Main",
                            on_devices_changed=monitor.devices_changed)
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
