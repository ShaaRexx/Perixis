"""Live device catalog updater & GitHub release checker (no re-install needed for new catalog devices)."""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

APP_VERSION = "2.0.0"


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


def load_effective_catalog() -> dict[str, Any]:
    """Load live AppData catalog if present & valid, otherwise fall back to bundled catalog."""
    for path in (get_live_catalog_path(), get_bundled_catalog_path()):
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("devices"), list):
                    return {
                        "source": "live" if path == get_live_catalog_path() else "bundled",
                        "version": data.get("version", 1),
                        "devices": data["devices"],
                        "path": str(path),
                    }
            except Exception:
                continue
    return {"source": "empty", "version": 0, "devices": [], "path": ""}


def update_catalog_from_url(url: str) -> dict[str, Any]:
    """Download a new catalog.json from GitHub raw URL and save to %APPDATA%\\Perixis\\catalog.json."""
    clean_url = (url or "").strip()
    if not clean_url.startswith("https://"):
        return {"ok": False, "error": "Güvenlik için yalnızca https:// catalog.json adresi desteklenir."}
    try:
        req = urllib.request.Request(clean_url, headers={"User-Agent": f"Perixis/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw_text = resp.read(2 * 1024 * 1024).decode("utf-8")
        data = json.loads(raw_text)
        if not isinstance(data, dict) or not isinstance(data.get("devices"), list):
            return {"ok": False, "error": "İndirilen dosya geçerli bir Perixis catalog.json değil."}
        dest = get_live_catalog_path()
        dest.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return {
            "ok": True,
            "version": data.get("version", 1),
            "count": len(data["devices"]),
        }
    except Exception as exc:
        return {"ok": False, "error": f"Güncelleme hatası: {exc}"}
