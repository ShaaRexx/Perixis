"""Live device catalog updater & GitHub release checker (no re-install needed for new catalog devices)."""
from __future__ import annotations

import json
import os
import re
import tempfile
import sys
import urllib.request
from pathlib import Path
from typing import Any

APP_VERSION = "2.8.0"


def get_live_catalog_path() -> Path:
    """User-writable catalog override path (%APPDATA%\\Perixis\\catalog.json)."""
    appdata = Path(os.environ.get("APPDATA", Path.home())) / "Perixis"
    appdata.mkdir(parents=True, exist_ok=True)
    return appdata / "catalog.json"


def get_bundled_catalog_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "devices" / "catalog.json"


MAX_CATALOG = 2 * 1024 * 1024


def _parse_catalog(raw: bytes) -> dict[str, Any]:
    def require(valid):
        if not valid:
            raise ValueError("catalog.json")

    def usb_id(value):
        require(isinstance(value, str) and re.fullmatch(r"0x[0-9a-fA-F]{4}", value))
        return int(value, 16)

    require(len(raw) <= MAX_CATALOG)
    data = json.loads(raw.decode("utf-8"))
    require(isinstance(data, dict) and data.keys() == {"version", "devices"})
    require(type(data["version"]) is int and 0 < data["version"] <= 2147483647)
    entries = data["devices"]
    require(isinstance(entries, list) and 0 < len(entries) <= 4096)
    ids, pairs = set(), set()
    for entry in entries:
        require(isinstance(entry, dict) and entry.keys() == {
            "id", "name", "brand", "category", "protocol", "vid", "pids"})
        for key in ("name", "brand", "id", "protocol"):
            val = entry[key]
            require(isinstance(val, str) and val.strip() and len(val) <= 128 and val.isprintable())
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", entry["id"]) and entry["id"] not in ids)
        ids.add(entry["id"])
        require(re.fullmatch(r"[a-z0-9_]+", entry["protocol"]))
        require(entry["category"] in ("mouse", "headset", "keyboard", "gamepad", "other"))
        vid = usb_id(entry["vid"])
        if entry["protocol"] == "logitech_hidpp_headset":
            require(vid == 0x046D and entry["category"] == "headset")
        require(isinstance(entry["pids"], list) and 0 < len(entry["pids"]) <= 128)
        for value in entry["pids"]:
            pair = (vid, usb_id(value))
            require(pair not in pairs)
            pairs.add(pair)
    return data


def load_effective_catalog() -> dict[str, Any]:
    """Load the newest valid catalog between bundled and live AppData override.

    Prevents an older cached %APPDATA%\\Perixis\\catalog.json from shadowing
    new devices shipped in a newer Perixis app update.
    """
    candidates: list[dict[str, Any]] = []
    for src, locate in (("live", get_live_catalog_path), ("bundled", get_bundled_catalog_path)):
        try:
            path = locate()
            with path.open("rb") as file:
                data = _parse_catalog(file.read(MAX_CATALOG + 1))
            candidates.append({**data, "source": src, "path": str(path)})
        except (OSError, ValueError, RecursionError):
            continue
    if not candidates:
        return {"source": "empty", "version": 0, "devices": [], "path": ""}
    # Prefer higher catalog version; on tie prefer larger device list (or bundled on exact tie)
    candidates.sort(
        key=lambda c: (c["version"], len(c["devices"]), 1 if c["source"] == "bundled" else 0),
        reverse=True,
    )
    return candidates[0]


def update_catalog_from_url(url: str) -> dict[str, Any]:
    """Download a new catalog.json from GitHub raw URL and save to %APPDATA%\\Perixis\\catalog.json."""
    clean_url = url.strip() if isinstance(url, str) else ""
    if clean_url != "https://raw.githubusercontent.com/ShaaRexx/Perixis/main/devices/catalog.json":
        return {"ok": False, "error": "ShaaRexx/Perixis / catalog.json"}
    try:
        req = urllib.request.Request(clean_url, headers={"User-Agent": f"Perixis/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.geturl() != clean_url:
                raise ValueError("catalog.json")
            raw = resp.read(MAX_CATALOG + 1)
        data = _parse_catalog(raw)
        dest = get_live_catalog_path()
        tmp = tempfile.NamedTemporaryFile(dir=dest.parent, delete=False)
        try:
            with tmp:
                tmp.write(raw)
            os.replace(tmp.name, dest)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        return {
            "ok": True,
            "version": data.get("version", 1),
            "count": len(data["devices"]),
        }
    except Exception as exc:
        return {"ok": False, "error": f"Güncelleme hatası: {exc}"}
