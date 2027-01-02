"""Persistent configuration manager and Windows startup helper for Perixis."""
from __future__ import annotations

import copy
import ctypes
import json
import os
import re
import tempfile
import uuid
import sys
import threading
import winreg
from pathlib import Path
from typing import Any


def detect_default_language() -> str:
    """Auto-detect Windows UI language on first launch ('tr' for Turkish Windows, 'en' otherwise)."""
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "tr" if (lang_id & 0x3FF) == 0x1F else "en"
    except Exception:
        return "en"


def _resolve_config_path() -> Path:
    if getattr(sys, "frozen", False):
        appdata = Path(os.environ.get("APPDATA", Path.home())) / "Perixis"
        appdata.mkdir(parents=True, exist_ok=True)
        dest = appdata / "config.json"
        # One-time migration from legacy GearHub folder if present
        legacy = Path(os.environ.get("APPDATA", Path.home())) / "GearHub" / "config.json"
        if not dest.exists() and legacy.exists():
            dest.write_text(legacy.read_text(encoding="utf-8"), encoding="utf-8")
        return dest
    return Path(__file__).resolve().parent.parent / "config.json"


CONFIG_PATH = _resolve_config_path()
RUN_REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "Perixis"

PROFILE_CONTROLS = {"rgb", "eq", "sidetone", "win_key_lock", "polling_hz", "dpi_slot"}


def valid_profile_options(profile: dict) -> bool:
    """Check optional v2.7 fields without requiring changes to older profiles."""
    disabled = profile.get("disabled_controls", [])
    if (not isinstance(disabled, list) or len(disabled) > len(PROFILE_CONTROLS)
            or not all(isinstance(k, str) and k in PROFILE_CONTROLS for k in disabled)
            or len(set(disabled)) != len(disabled)):
        return False
    output = profile.get("output_volume")
    if output is not None and (type(output) is not int or not 0 <= output <= 100):
        return False
    levels = profile.get("app_volumes", {})
    return (isinstance(levels, dict) and len(levels) <= 32
            and all(isinstance(k, str) and k.isprintable() and len(k) <= 255
                    and re.fullmatch(r'(?i)[^\\/:*?"<>|]+\.exe', k)
                    and type(v) is int and 0 <= v <= 100 for k, v in levels.items())
            and len({k.lower() for k in levels}) == len(levels))


DEFAULT_PROFILES: list[dict[str, Any]] = [
    {
        "id": "default",
        "name": "Varsayılan (Masaüstü)",
        "icon": "⚡",
        "builtin": True,
        "exe_triggers": [],
        "g733": {
            "rgb_mode": "fixed",
            "color_top": "#00e5ff",
            "color_bottom": "#7c3aed",
            "brightness": 100,
            "speed": 2000,
            "eq": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            "sidetone": 0,
        },
        "w1": {"polling_hz": 1000, "dpi_slot": None},
        "keyboard": {"win_key_lock": False},
    },
    {
        "id": "fps",
        "name": "FPS Modu",
        "icon": "🎯",
        "builtin": True,
        "exe_triggers": ["VALORANT-Win64-Shipping.exe", "cs2.exe", "r5apex.exe", "TslGame.exe"],
        "g733": {
            "rgb_mode": "fixed",
            "color_top": "#ef4444",
            "color_bottom": "#f97316",
            "brightness": 100,
            "speed": 2000,
            "eq": [-2, -1, 0, 1, 2, 3, 5, 6, 4, 2],
            "sidetone": 15,
        },
        "w1": {"polling_hz": 2000, "dpi_slot": None},
        "keyboard": {"win_key_lock": True},
    },
    {
        "id": "music",
        "name": "Müzik & Sinema",
        "icon": "🎵",
        "builtin": True,
        "exe_triggers": [],
        "g733": {
            "rgb_mode": "breathing",
            "color_top": "#8b5cf6",
            "color_bottom": "#38bdf8",
            "brightness": 85,
            "speed": 4000,
            "eq": [4, 3, 1, 0, -1, 0, 2, 3, 4, 3],
            "sidetone": 0,
        },
        "w1": {"polling_hz": 1000, "dpi_slot": None},
        "keyboard": {"win_key_lock": False},
    },
    {
        "id": "night",
        "name": "Gece Modu (Işıksız)",
        "icon": "🌙",
        "builtin": True,
        "exe_triggers": [],
        "g733": {
            "rgb_mode": "off",
            "color_top": "#000000",
            "color_bottom": "#000000",
            "brightness": 0,
            "speed": 2000,
            "eq": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            "sidetone": 0,
        },
        "w1": {"polling_hz": 1000, "dpi_slot": None},
        "keyboard": {"win_key_lock": False},
    },
]

DEFAULT_HOTKEYS: list[dict[str, Any]] = [
    {"action": "profile:default", "label": "Varsayılan Profil", "combo": "Ctrl+Alt+Shift+F9", "enabled": True},
    {"action": "profile:fps", "label": "FPS Modu", "combo": "Ctrl+Alt+Shift+F10", "enabled": True},
    {"action": "profile:night", "label": "Gece Modu (Işıkları Kapat)", "combo": "Ctrl+Alt+Shift+F11", "enabled": True},
    {"action": "mic_toggle", "label": "Mikrofon Sustur / Aç", "combo": "Ctrl+Alt+Shift+F12", "enabled": True},
]

DEFAULT_MACROS: list[dict[str, Any]] = [
    {
        "id": "macro-double-click",
        "name": "Hızlı Çift Tık",
        "trigger": "mouse_x2",
        "enabled": False,
        "repeat": 1,
        "block_original": True,
        "steps": [
            {"type": "click", "value": "left"},
            {"type": "delay", "value": 45},
            {"type": "click", "value": "left"},
        ],
    },
]

DEFAULT_CONFIG: dict[str, Any] = {
    "app": {
        "language": "tr",         # "tr" | "en"
        "theme": "dark",          # "dark" | "light"
        "accent": "neutral",      # "neutral" | "blue" | "purple" | "red" | "green" | "orange" | "teal"
        "start_with_windows": False,
        "auto_reapply": True,
        "auto_game_profiles": True,
        "prefer_foreground": False,
        "hotkeys_enabled": True,
        "osd_notifications": False,
        "tray_battery_icons": True,
        "catalog_url": "",
        "github_repo": "",
        "low_battery_threshold": 15,
        "active_profile_id": "default",
        "last_seen_version": "",
        "hotkeys": DEFAULT_HOTKEYS,
    },
    "g733": {
        "colorway": "white",
        "sync_zones": False,
        "sidetone": 0,
        "eq": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        "rgb": {
            "1": {"mode": "fixed", "color": "#00e5ff", "brightness": 100, "speed": 2000},
            "0": {"mode": "fixed", "color": "#7c3aed", "brightness": 100, "speed": 2000},
        },
    },
    "profiles": DEFAULT_PROFILES,
    "custom_devices": [],
    "hidden_devices": [],
    "macros": DEFAULT_MACROS,
    "device_colorways": {},
    "headset_settings": {},
}


def migrate_legacy_settings(data):
    """Apply historical defaults to an owned settings object before validation."""
    app = data.get("app") if isinstance(data, dict) else None
    if isinstance(app, dict):
        app.setdefault("prefer_foreground", False)
        if isinstance(app.get("hotkeys"), list):
            for shortcut in app["hotkeys"]:
                if isinstance(shortcut, dict):
                    shortcut.setdefault("enabled", True)
    return data


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


def get_windows_autostart() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, RUN_VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_windows_autostart(enabled: bool) -> bool:
    """Register or remove GearHub from HKCU Run key."""
    if getattr(sys, "frozen", False):
        cmd = f'"{Path(sys.executable)}" --minimized'
    else:
        project_root = Path(__file__).resolve().parent.parent
        main_script = project_root / "main.py"
        py_exe = Path(sys.executable)
        pythonw = py_exe.with_name("pythonw.exe")
        launcher = pythonw if pythonw.exists() else py_exe
        cmd = f'"{launcher}" "{main_script}" --minimized'

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, RUN_VALUE_NAME)
            except FileNotFoundError:
                pass
    return get_windows_autostart()


def write_json_atomic(path: Path, data: dict) -> None:
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                         prefix=path.name + ".", delete=False) as stream:
            tmp = Path(stream.name)
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)

class ConfigManager:
    """Thread-safe JSON config store."""

    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        self._lock = threading.RLock()
        self.data: dict[str, Any] = self._load()
        # Sync autostart flag and self-heal path if Perixis.exe was moved to a new folder
        has_autostart = get_windows_autostart()
        self.data["app"]["start_with_windows"] = has_autostart
        if has_autostart and getattr(sys, "frozen", False):
            try:
                set_windows_autostart(True)
            except Exception:
                pass

    def _load(self) -> dict[str, Any]:
        defaults = copy.deepcopy(DEFAULT_CONFIG)
        defaults["app"]["language"] = detect_default_language()
        if not self.path.exists():
            return defaults
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return migrate_legacy_settings(_deep_merge(defaults, raw))
        except Exception as exc:
            print(f"[ConfigManager] Failed to load config.json: {exc}")
        return defaults

    def save(self) -> None:
        with self._lock:
            write_json_atomic(self.path, self.data)

    def get_all(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self.data)

    def update_g733_rgb(
        self, zone: int, mode: str, color: str, brightness: int, speed: int
    ) -> None:
        with self._lock:
            self.data["g733"]["rgb"][str(zone)] = {
                "mode": mode,
                "color": color,
                "brightness": int(brightness),
                "speed": int(speed),
            }
        self.save()

    def set_g733_sync_zones(self, synced: bool) -> None:
        with self._lock:
            self.data["g733"]["sync_zones"] = bool(synced)
        self.save()

    def set_g733_colorway(self, colorway: str) -> str:
        allowed = ("black", "white", "blue", "lilac")
        val = colorway if colorway in allowed else "white"
        with self._lock:
            self.data["g733"]["colorway"] = val
        self.save()
        return val

    def set_g733_sidetone(self, level: int) -> None:
        with self._lock:
            self.data["g733"]["sidetone"] = int(level)
        self.save()

    def set_g733_eq(self, gains: list[int]) -> None:
        with self._lock:
            self.data["g733"]["eq"] = [int(g) for g in gains[:10]]
        self.save()

    def set_app_setting(self, key: str, value: Any) -> dict[str, Any]:
        if key == "start_with_windows":
            actual = set_windows_autostart(bool(value))
            with self._lock:
                self.data["app"]["start_with_windows"] = actual
            self.save()
            return {"ok": True, "start_with_windows": actual}

        with self._lock:
            self.data["app"][key] = value
        self.save()
        return {"ok": True, key: value}

    # --- Profile storage helpers ---
    def get_profiles(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self.data.get("profiles", DEFAULT_PROFILES))

    def get_profile(self, profile_id: str) -> dict[str, Any] | None:
        for p in self.get_profiles():
            if p.get("id") == profile_id:
                return p
        return None

    @staticmethod
    def validate_profile(data: dict[str, Any]) -> None:
        """Validate a profile export before assigning a new identity or saving."""
        def require(valid):
            if not valid:
                raise ValueError("Geçersiz profil JSON formatı")

        def text(value, limit):
            return isinstance(value, str) and len(value) <= limit and value.isprintable()

        def bounded(value, lo, hi):
            return type(value) is int and lo <= value <= hi

        template = DEFAULT_PROFILES[0]
        require(isinstance(data, dict) and data.keys() <= template.keys() | {
            "disabled_controls", "output_volume", "app_volumes"})
        require(valid_profile_options(data))
        require(text(data.get("name"), 100) and data["name"].strip())
        require(text(data.get("icon", ""), 32) and text(data.get("id", ""), 128))
        require(type(data.get("builtin", False)) is bool)
        triggers = data.get("exe_triggers", [])
        require(isinstance(triggers, list) and len(triggers) <= 64)
        for exe in triggers:
            require(text(exe, 255) and re.fullmatch(r'(?i)[^\\/:*?"<>|]+\.exe', exe))
        for key in ("g733", "w1", "keyboard"):
            group = data.get(key, {})
            require(isinstance(group, dict) and group.keys() <= template[key].keys())
        g = data.get("g733", {})
        require(g.get("rgb_mode", "fixed") in ("fixed", "cycle", "off", "breathing"))
        for key in ("color_top", "color_bottom"):
            value = g.get(key, "#000000")
            require(isinstance(value, str) and re.fullmatch("#[0-9a-fA-F]{6}", value))
        require(bounded(g.get("brightness", 100), 0, 100))
        require(bounded(g.get("sidetone", 0), 0, 100))
        require(bounded(g.get("speed", 2000), 500, 10000))
        eq = g.get("eq", [0] * 10)
        require(isinstance(eq, list) and len(eq) == 10 and all(bounded(v, -12, 12) for v in eq))
        w = data.get("w1", {})
        hz = w.get("polling_hz")
        require(hz is None or (type(hz) is int and hz in (125, 250, 500, 1000, 2000, 4000, 8000)))
        require(w.get("dpi_slot") is None or bounded(w["dpi_slot"], 0, 3))
        require(type(data.get("keyboard", {}).get("win_key_lock", False)) is bool)

    def import_profile(self, data: dict[str, Any]) -> dict[str, Any]:
        self.validate_profile(data)
        profile = copy.deepcopy(data)
        profile.update(id=f"imported-{uuid.uuid4().hex}", builtin=False, name=data["name"].strip())
        return self.upsert_profile(profile)

    def upsert_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            profiles = self.data.setdefault("profiles", copy.deepcopy(DEFAULT_PROFILES))
            replaced = False
            for i, existing in enumerate(profiles):
                if existing.get("id") == profile.get("id"):
                    profiles[i] = copy.deepcopy(profile)
                    replaced = True
                    break
            if not replaced:
                profiles.append(copy.deepcopy(profile))
        self.save()
        return profile

    def delete_profile(self, profile_id: str) -> bool:
        with self._lock:
            profiles = self.data.get("profiles", [])
            before = len(profiles)
            self.data["profiles"] = [
                p for p in profiles if not (p.get("id") == profile_id and not p.get("builtin"))
            ]
            deleted = len(self.data["profiles"]) < before
            if deleted and self.data["app"].get("active_profile_id") == profile_id:
                self.data["app"]["active_profile_id"] = "default"
        if deleted:
            self.save()
        return deleted

    # --- Custom (manually added) USB devices ---
    def get_custom_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self.data.get("custom_devices", []))

    def add_custom_device(self, entry: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            items = self.data.setdefault("custom_devices", [])
            items[:] = [
                d for d in items
                if not (d.get("vid") == entry.get("vid") and d.get("pid") == entry.get("pid"))
            ]
            items.append(copy.deepcopy(entry))
        self.save()
        return entry

    def remove_custom_device(self, device_id: str) -> bool:
        with self._lock:
            items = self.data.get("custom_devices", [])
            before = len(items)
            self.data["custom_devices"] = [d for d in items if d.get("id") != device_id]
            removed = len(self.data["custom_devices"]) < before
        if removed:
            self.save()
        return removed

    def purge_custom_devices_by_pairs(self, pairs: set[tuple[int, int]]) -> int:
        """Remove stale manual devices whose (vid, pid) is now natively supported or filtered."""
        if not pairs:
            return 0
        with self._lock:
            items = self.data.get("custom_devices", [])
            kept: list[dict[str, Any]] = []
            purged = 0
            for d in items:
                try:
                    pair = (int(str(d.get("vid", "0")), 16), int(str(d.get("pid", "0")), 16))
                except Exception:
                    kept.append(d)
                    continue
                if pair in pairs:
                    purged += 1
                else:
                    kept.append(d)
            if purged:
                self.data["custom_devices"] = kept
        if purged:
            self.save()
        return purged

    # --- Hidden / Removed Auto-Detected Devices (VID:PID pairs) ---
    def get_hidden_device_pairs(self) -> set[tuple[int, int]]:
        out: set[tuple[int, int]] = set()
        with self._lock:
            raw = self.data.get("hidden_devices", [])
        for item in raw if isinstance(raw, list) else []:
            try:
                v_s, p_s = str(item).split(":", 1)
                out.add((int(v_s, 16), int(p_s, 16)))
            except Exception:
                continue
        return out

    def hide_device_pair(self, vid: int, pid: int, *, name: str = "", native: bool | None = None) -> None:
        key = f"0x{int(vid):04X}:0x{int(pid):04X}"
        with self._lock:
            items = self.data.setdefault("hidden_devices", [])
            if all(str(x).upper() != key.upper() for x in items):
                items.append(key)
                if name or native is not None:
                    self.data.setdefault("hidden_details", {})[key] = {"name": name, "native": native}
        self.save()

    def unhide_device_pair(self, vid: int, pid: int) -> None:
        key_up = f"0x{int(vid):04X}:0x{int(pid):04X}".upper()
        with self._lock:
            items = self.data.get("hidden_devices", [])
            before = len(items)
            self.data["hidden_devices"] = [x for x in items if str(x).upper() != key_up]
            changed = len(self.data["hidden_devices"]) < before
            self.data.get("hidden_details", {}).pop(f"0x{vid:04X}:0x{pid:04X}", None)
        if changed:
            self.save()

    def clear_hidden_devices(self) -> None:
        with self._lock:
            had = bool(self.data.get("hidden_devices"))
            self.data["hidden_devices"] = []
            self.data.pop("hidden_details", None)
        if had:
            self.save()

    # --- Customizable Global Hotkeys ---
    def get_hotkeys(self) -> list[dict[str, Any]]:
        with self._lock:
            hks = self.data["app"].get("hotkeys")
            if not isinstance(hks, list) or not hks:
                return copy.deepcopy(DEFAULT_HOTKEYS)
            return copy.deepcopy(hks)

    def set_hotkey(self, action: str, combo: str) -> list[dict[str, Any]]:
        with self._lock:
            hks = self.data["app"].setdefault("hotkeys", copy.deepcopy(DEFAULT_HOTKEYS))
            for item in hks:
                if item.get("action") == action:
                    item["combo"] = combo
                    break
        self.save()
        return self.get_hotkeys()

    def set_hotkey_enabled(self, action: str, enabled: bool) -> list[dict[str, Any]]:
        with self._lock:
            hks = self.data["app"].setdefault("hotkeys", copy.deepcopy(DEFAULT_HOTKEYS))
            for item in hks:
                if item.get("action") == action:
                    item["enabled"] = bool(enabled)
                    break
        self.save()
        return self.get_hotkeys()

    def reset_hotkeys(self) -> list[dict[str, Any]]:
        with self._lock:
            self.data["app"]["hotkeys"] = copy.deepcopy(DEFAULT_HOTKEYS)
        self.save()
        return self.get_hotkeys()

    # --- Mouse Macros ---
    def get_macros(self) -> list[dict[str, Any]]:
        with self._lock:
            items = self.data.get("macros")
            if not isinstance(items, list):
                return copy.deepcopy(DEFAULT_MACROS)
            return copy.deepcopy(items)

    def upsert_macro(self, macro: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            items = self.data.setdefault("macros", copy.deepcopy(DEFAULT_MACROS))
            replaced = False
            for i, existing in enumerate(items):
                if existing.get("id") == macro.get("id"):
                    items[i] = copy.deepcopy(macro)
                    replaced = True
                    break
            if not replaced:
                items.append(copy.deepcopy(macro))
            if macro.get("enabled"):
                for other in items:
                    if other.get("id") != macro["id"] and other.get("trigger") == macro["trigger"]:
                        other["enabled"] = False
        self.save()
        return macro

    def set_macro_enabled(self, macro_id: str, enabled: bool) -> list[dict[str, Any]]:
        with self._lock:
            items = self.data.setdefault("macros", copy.deepcopy(DEFAULT_MACROS))
            target_trigger = None
            for m in items:
                if m.get("id") == macro_id:
                    m["enabled"] = bool(enabled)
                    if enabled:
                        target_trigger = m.get("trigger")
                    break
            # Ensure only one macro is enabled per physical trigger button
            if target_trigger:
                for m in items:
                    if m.get("id") != macro_id and m.get("trigger") == target_trigger:
                        m["enabled"] = False
        self.save()
        return self.get_macros()

    def delete_macro(self, macro_id: str) -> bool:
        with self._lock:
            items = self.data.get("macros", [])
            before = len(items)
            self.data["macros"] = [m for m in items if m.get("id") != macro_id]
            deleted = len(self.data["macros"]) < before
        if deleted:
            self.save()
        return deleted

    # --- Universal Device Colorways ---
    def get_device_colorways(self) -> dict[str, str]:
        with self._lock:
            raw = self.data.get("device_colorways")
            return copy.deepcopy(raw) if isinstance(raw, dict) else {}

    def set_device_colorway(self, device_id: str, colorway: str) -> dict[str, str]:
        with self._lock:
            mapping = self.data.setdefault("device_colorways", {})
            mapping[str(device_id)] = str(colorway)
        self.save()
        return self.get_device_colorways()

    # --- Per-Headset Persisted EQ / Lighting / 7.1 Settings ---
    def get_headset_settings(self, device_id: str) -> dict[str, Any]:
        with self._lock:
            all_hs = self.data.get("headset_settings")
            if isinstance(all_hs, dict) and isinstance(all_hs.get(device_id), dict):
                return copy.deepcopy(all_hs[device_id])
        return {}

    def set_headset_setting(self, device_id: str, key: str, value: Any) -> dict[str, Any]:
        with self._lock:
            all_hs = self.data.setdefault("headset_settings", {})
            entry = all_hs.setdefault(str(device_id), {})
            entry[str(key)] = copy.deepcopy(value)
        self.save()
        return self.get_headset_settings(device_id)
