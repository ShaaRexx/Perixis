"""Unified profile engine that applies settings across all connected peripherals at once."""
from __future__ import annotations

import re
import time
from typing import Any

from core.config_manager import ConfigManager
from core.scanner import DeviceManager
from devices.asus_mouse import AsusRogMouse
from devices.compx_mouse import CompxMouse
from devices.generic_keyboard import GamepowerKeyboard, WinKeyBlocker
from devices.generic_usb import GenericUSBDevice
from devices.headset_family import UniversalHeadset
from devices.logitech_g733 import LogitechG733
from devices.logitech_mouse import LogitechGMouse
from devices.wraith_w1 import WraithW1


class ProfileEngine:
    """Applies, creates, and manages cross-device profiles universally across all brands."""

    def __init__(
        self,
        manager: DeviceManager,
        config: ConfigManager,
        global_win_blocker: WinKeyBlocker | None = None,
    ):
        self.manager = manager
        self.config = config
        self.global_win_blocker = global_win_blocker

    def apply_profile(self, profile_id: str) -> dict[str, Any]:
        profile = self.config.get_profile(profile_id)
        if not profile:
            return {"ok": False, "error": f"Profil bulunamadı: {profile_id}"}

        applied: list[str] = []

        # 1. Logitech G733
        g733_cfg = profile.get("g733")
        g733 = self.manager.get("logitech-g733")
        if isinstance(g733, LogitechG733) and isinstance(g733_cfg, dict):
            mode = g733_cfg.get("rgb_mode", "fixed")
            c_top = g733_cfg.get("color_top", "#00e5ff")
            c_bot = g733_cfg.get("color_bottom", "#7c3aed")
            bright = int(g733_cfg.get("brightness", 100))
            speed = int(g733_cfg.get("speed", 2000))

            g733.set_rgb_zone(1, mode, c_top, bright, speed)
            g733.set_rgb_zone(0, mode, c_bot, bright, speed)
            self.config.update_g733_rgb(1, mode, c_top, bright, speed)
            self.config.update_g733_rgb(0, mode, c_bot, bright, speed)

            if isinstance(g733_cfg.get("eq"), list) and len(g733_cfg["eq"]) == 10:
                g733.set_eq_bands(g733_cfg["eq"])
                self.config.set_g733_eq(g733_cfg["eq"])

            if "sidetone" in g733_cfg:
                g733.set_sidetone(int(g733_cfg["sidetone"]))
                self.config.set_g733_sidetone(int(g733_cfg["sidetone"]))
            applied.append("Logitech G733")

        # 1b. All other headsets (SteelSeries/HyperX/Corsair/Razer/ATK/ASUS ROG)
        if isinstance(g733_cfg, dict):
            for dev_id, dev in list(self.manager.devices.items()):
                if isinstance(dev, UniversalHeadset):
                    try:
                        changed_hs = False
                        if not dev.wired and "sidetone" in g733_cfg:
                            dev.set_sidetone(int(g733_cfg["sidetone"]))
                            self.config.set_headset_setting(dev_id, "sidetone", int(g733_cfg["sidetone"]))
                            changed_hs = True
                        if dev.has_hw_eq and isinstance(g733_cfg.get("eq"), list) and len(g733_cfg["eq"]) == 10:
                            dev.set_eq(g733_cfg["eq"])
                            self.config.set_headset_setting(dev_id, "eq", list(g733_cfg["eq"]))
                            changed_hs = True
                        if dev.has_lighting and "rgb_mode" in g733_cfg:
                            l_res = dev.set_lighting(
                                str(g733_cfg.get("rgb_mode", "fixed")),
                                str(g733_cfg.get("color_top", "#00e5ff")),
                                int(g733_cfg.get("brightness", 100)),
                            )
                            if l_res.get("ok"):
                                self.config.set_headset_setting(dev_id, "lighting", l_res["lighting"])
                            changed_hs = True
                        if changed_hs:
                            applied.append(dev.get_info().name)
                    except Exception:
                        pass

        # 2. All connected mice (Wraith W1, Compx/VXE/ATK/Scyrox/Lamzu, ASUS ROG, Logitech G)
        w1_cfg = profile.get("w1")
        if isinstance(w1_cfg, dict):
            for dev in list(self.manager.devices.values()):
                if isinstance(dev, (WraithW1, CompxMouse, AsusRogMouse)):
                    try:
                        if w1_cfg.get("polling_hz") is not None:
                            dev.set_polling_rate(int(w1_cfg["polling_hz"]))
                        if w1_cfg.get("dpi_slot") is not None:
                            dev.switch_dpi_slot(int(w1_cfg["dpi_slot"]))
                        applied.append(dev.get_info().name)
                    except Exception:
                        pass
                elif isinstance(dev, LogitechGMouse):
                    if w1_cfg.get("polling_hz") is not None:
                        try:
                            dev.set_polling_rate(int(w1_cfg["polling_hz"]))
                            applied.append(dev.get_info().name)
                        except Exception:
                            pass

        # 3. Universal Windows Key Lock (works on EVERY PC/laptop + any connected keyboard)
        kb_cfg = profile.get("keyboard")
        if isinstance(kb_cfg, dict) and "win_key_lock" in kb_cfg:
            lock_val = bool(kb_cfg["win_key_lock"])
            kb_applied = False
            for dev in list(self.manager.devices.values()):
                if isinstance(dev, GamepowerKeyboard):
                    dev.set_win_key_lock(lock_val)
                    applied.append(dev.get_info().name)
                    kb_applied = True
                elif isinstance(dev, GenericUSBDevice) and dev.category == "keyboard":
                    dev.set_win_key_lock(lock_val)
                    applied.append(dev.get_info().name)
                    kb_applied = True
            if self.global_win_blocker is not None:
                self.global_win_blocker.set_enabled(lock_val)
                if not kb_applied:
                    applied.append("Windows Tuşu Kilidi")

        self.config.set_app_setting("active_profile_id", profile_id)
        return {"ok": True, "profile": profile, "applied": applied}

    def create_profile_from_current(
        self,
        name: str,
        icon: str = "✨",
        exe_triggers_raw: str = "",
        polling_hz: int = 1000,
        win_key_lock: bool = False,
    ) -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            return {"ok": False, "error": "Profil adı boş olamaz"}

        slug = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-") or "custom"
        pid = f"{slug}-{int(time.time()) % 10000}"

        triggers = [
            t.strip() for t in re.split(r"[,;\n]+", exe_triggers_raw or "") if t.strip()
        ]

        saved_g733 = self.config.get_all()["g733"]
        top_rgb = saved_g733["rgb"].get("1", {})
        bot_rgb = saved_g733["rgb"].get("0", {})

        profile = {
            "id": pid,
            "name": clean_name,
            "icon": icon or "✨",
            "builtin": False,
            "exe_triggers": triggers,
            "g733": {
                "rgb_mode": top_rgb.get("mode", "fixed"),
                "color_top": top_rgb.get("color", "#00e5ff"),
                "color_bottom": bot_rgb.get("color", "#7c3aed"),
                "brightness": int(top_rgb.get("brightness", 100)),
                "speed": int(top_rgb.get("speed", 2000)),
                "eq": list(saved_g733.get("eq", [0] * 10)),
                "sidetone": int(saved_g733.get("sidetone", 0)),
            },
            "w1": {"polling_hz": int(polling_hz), "dpi_slot": None},
            "keyboard": {"win_key_lock": bool(win_key_lock)},
        }
        self.config.upsert_profile(profile)
        return {"ok": True, "profile": profile}

    def update_profile(self, profile_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        existing = self.config.get_profile(profile_id)
        if not existing:
            return {"ok": False, "error": f"Profil bulunamadı: {profile_id}"}

        name = str(updates.get("name", existing.get("name", ""))).strip()
        if not name:
            return {"ok": False, "error": "Profil adı boş olamaz"}

        exe_raw = updates.get("exe_triggers")
        if isinstance(exe_raw, str):
            triggers = [t.strip() for t in re.split(r"[,;\n]+", exe_raw) if t.strip()]
        elif isinstance(exe_raw, list):
            triggers = [str(t).strip() for t in exe_raw if str(t).strip()]
        else:
            triggers = list(existing.get("exe_triggers", []))

        g_in = updates.get("g733") or {}
        g_old = existing.get("g733") or {}
        eq_val = g_in.get("eq", g_old.get("eq", [0] * 10))
        if not isinstance(eq_val, list) or len(eq_val) != 10:
            eq_val = [0] * 10

        w_in = updates.get("w1") or {}
        w_old = existing.get("w1") or {}
        poll_raw = w_in.get("polling_hz", w_old.get("polling_hz"))
        slot_raw = w_in.get("dpi_slot", w_old.get("dpi_slot"))

        kb_in = updates.get("keyboard") or {}
        kb_old = existing.get("keyboard") or {}

        updated = {
            "id": existing["id"],
            "name": name,
            "icon": existing.get("icon", ""),
            "builtin": bool(existing.get("builtin", False)),
            "exe_triggers": triggers,
            "g733": {
                "rgb_mode": str(g_in.get("rgb_mode", g_old.get("rgb_mode", "fixed"))),
                "color_top": str(g_in.get("color_top", g_old.get("color_top", "#00e5ff"))),
                "color_bottom": str(g_in.get("color_bottom", g_old.get("color_bottom", "#7c3aed"))),
                "brightness": max(0, min(100, int(g_in.get("brightness", g_old.get("brightness", 100))))),
                "speed": max(500, min(10000, int(g_in.get("speed", g_old.get("speed", 2000))))),
                "eq": [max(-12, min(12, int(v))) for v in eq_val],
                "sidetone": max(0, min(100, int(g_in.get("sidetone", g_old.get("sidetone", 0))))),
            },
            "w1": {
                "polling_hz": int(poll_raw) if poll_raw not in (None, "", "none") else None,
                "dpi_slot": int(slot_raw) if slot_raw not in (None, "", "none") else None,
            },
            "keyboard": {
                "win_key_lock": bool(kb_in.get("win_key_lock", kb_old.get("win_key_lock", False))),
            },
        }
        self.config.upsert_profile(updated)

        # If editing the currently active profile, re-apply immediately so changes take effect live
        if self.config.get_all()["app"].get("active_profile_id") == profile_id:
            self.apply_profile(profile_id)

        return {"ok": True, "profile": updated}
