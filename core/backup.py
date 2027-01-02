"""Local, data-only Perixis settings backups. Never take a filesystem path from JavaScript."""
from __future__ import annotations

import errno
import json
import re
from pathlib import Path

from core.lighting import valid_scene
from core.catalog_updater import APP_VERSION
from core.config_manager import ConfigManager, DEFAULT_CONFIG, migrate_legacy_settings, write_json_atomic

LIMIT = 4 * 1024 * 1024


def failure(exc, *, reading=False):
    """Expose a localized error category without disclosing paths or settings."""
    if isinstance(exc, PermissionError):
        code = "BACKUP_PERMISSION"
    elif isinstance(exc, OSError):
        code = "BACKUP_SPACE" if exc.errno == errno.ENOSPC else "BACKUP_IO"
    elif isinstance(exc, (ValueError, TypeError, KeyError, AttributeError)):
        code = "BACKUP_INVALID" if reading else "BACKUP_INCOMPATIBLE"
    else:
        code = "BACKUP_FAILED"
    return {"ok": False, "error": code}


def require(valid):
    if not valid:
        raise ValueError("Invalid Perixis backup")


def text(value, limit=256):
    return isinstance(value, str) and len(value) <= limit and value.isprintable()


def percent(value):
    return type(value) is int and 0 <= value <= 100


def check_eq(values):
    require(isinstance(values, list) and len(values) == 10 and
            all(type(v) is int and -12 <= v <= 12 for v in values))


def check_light(data):
    require(isinstance(data, dict) and data.get("mode") in ("fixed", "breathing", "cycle", "off", "rainbow"))
    require(re.fullmatch(r"#[0-9a-fA-F]{6}", data.get("color", "")) and percent(data.get("brightness")))
    require(type(data.get("speed", 2000)) is int and 0 <= data.get("speed", 2000) <= 60000)


def check_macro(macro):
    require(macro["trigger"] in ("mouse_x1", "mouse_x2", "mouse_middle"))
    require(type(macro["enabled"]) is bool and type(macro["block_original"]) is bool)
    require(type(macro["repeat"]) is int and 1 <= macro["repeat"] <= 20)
    require(isinstance(macro["steps"], list) and 1 <= len(macro["steps"]) <= 50)
    for step in macro["steps"]:
        kind, value = step["type"], step["value"]
        require((kind == "delay" and type(value) is int and 0 <= value <= 5000)
                or (kind == "key" and text(value, 80))
                or (kind == "click" and value in ("left", "right", "middle")))


def validate(data):
    require(isinstance(data, dict) and DEFAULT_CONFIG.keys() <= data.keys()
            and data.keys() <= DEFAULT_CONFIG.keys() | {"hidden_details"})
    app = data["app"]
    require(isinstance(app, dict) and app.keys() <= DEFAULT_CONFIG["app"].keys() | {"battery_rules", "lighting_sync", "lightbars"})
    if "lighting_sync" in app:
        require(valid_scene(app["lighting_sync"]))
    for key, color in app.get("lightbars", {}).items():
        require(text(key) and re.fullmatch("#[0-9a-fA-F]{6}", color))
    for key, default in DEFAULT_CONFIG["app"].items():
        require(type(app.get(key)) is type(default))
    require(app["language"] in ("en", "tr") and app["theme"] in ("light", "dark"))
    require(app["accent"] in ("neutral", "blue", "purple", "red", "green", "orange", "teal"))
    require(percent(app["low_battery_threshold"]))
    for key, rule in app.get("battery_rules", {}).items():
        require(text(key) and isinstance(rule, dict) and type(rule.get("full")) is bool)
        require(percent(rule.get("threshold", 0)))
    for hotkey in app["hotkeys"]:
        require(isinstance(hotkey, dict) and type(hotkey.get("enabled")) is bool)
        require(all(text(hotkey.get(k)) for k in ("combo", "action", "label")))
    for group in ("profiles", "macros", "custom_devices"):
        entries = data[group]
        require(isinstance(entries, list) and all(isinstance(d, dict) and text(d.get("id")) and d["id"]
                and text(d.get("name")) for d in entries))
        require(len({d["id"] for d in entries}) == len(entries))
    require(any(p["id"] == "default" for p in data["profiles"]))
    for profile in data["profiles"]:
        ConfigManager.validate_profile(profile)
    for macro in data["macros"]:
        check_macro(macro)
    for dev in data["custom_devices"]:
        require(dev["category"] in ("keyboard", "headset", "mouse", "gamepad", "other"))
        require(all(re.fullmatch(r"(?i)(0x)?[0-9a-f]{1,4}", dev[k]) for k in ("vid", "pid")))
        require(text(dev.get("brand", "")) and text(dev.get("protocol", "")))
    require(isinstance(data["hidden_devices"], list))
    for key in data["hidden_devices"]:
        require(re.fullmatch(r"(?i)0x[0-9a-f]{4}:0x[0-9a-f]{4}", key))
    for row in data.get("hidden_details", {}).values():
        require(text(row["name"]) and type(row.get("native")) in (bool, type(None)))
    g = data["g733"]
    require(percent(g["sidetone"]) and type(g["sync_zones"]) is bool and text(g["colorway"]))
    check_eq(g["eq"])
    for zone in ("0", "1"):
        check_light(g["rgb"][zone])
    for value in data["device_colorways"].values():
        require(text(value))
    for settings in data["headset_settings"].values():
        require(isinstance(settings, dict))
        slots = settings.get("eq_slots", {})
        require(isinstance(slots, dict) and slots.keys() <= {"A", "B", "C"})
        for gains in slots.values():
            check_eq(gains)
        if "eq" in settings:
            check_eq(settings["eq"])
        if "lighting" in settings:
            check_light(settings["lighting"])
        require(percent(settings.get("sidetone", 0)) and type(settings.get("surround_71", False)) is bool)
        require(type(settings.get("mic_led", 0)) is int and 0 <= settings.get("mic_led", 0) <= 3)
        require(type(settings.get("inactive_min", 0)) is int and 0 <= settings.get("inactive_min", 0) <= 255)


def export_settings(config, path):
    data = migrate_legacy_settings(config.get_all())
    # Do not transfer local startup registration or private update URLs.
    for key in ("start_with_windows", "last_seen_version", "github_repo", "catalog_url"):
        data["app"][key] = DEFAULT_CONFIG["app"][key]
    validate(data)
    document = {"format": "perixis-settings", "schema": 1, "version": APP_VERSION, "settings": data}
    require(len(json.dumps(document, ensure_ascii=False, indent=2).encode()) <= LIMIT)
    write_json_atomic(path, document)


def read_settings(path: Path):
    require(path.suffix.lower() == ".perixis" and path.is_file())
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    require(len(raw) <= LIMIT)
    document = json.loads(raw.decode("utf-8-sig"))
    require(document["format"] == "perixis-settings" and type(document["schema"]) is int and document["schema"] == 1)
    migrate_legacy_settings(document["settings"])
    validate(document["settings"])
    return document["settings"]


def safety_copy(config, reason):
    folder = config.path.parent / "backups"
    folder.mkdir(exist_ok=True)
    export_settings(config, folder / f"before-{reason}.perixis")


def restore_settings(config, data):
    validate(data)
    with config._lock:
        safety_copy(config, "restore")
        # OS startup registration and package/update state belong to this PC.
        for key in ("start_with_windows", "last_seen_version", "github_repo", "catalog_url"):
            data["app"][key] = config.data["app"][key]
        write_json_atomic(config.path, data)
        config.data = data
