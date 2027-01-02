"""Unified profile engine that applies settings across all connected peripherals at once."""
from __future__ import annotations

from functools import partial
import re
import time
from typing import Any

from core.config_manager import ConfigManager, valid_profile_options
from core import audio_manager, lighting
from core.scanner import DeviceManager
from core.profile_restore import ProfileRestore
from devices.brands.asus.mouse import AsusRogMouse
from devices.protocols.compx import CompxMouse
from devices.generic.keyboard import GLOBAL_WIN_BLOCKER, WinKeyBlocker
from devices.categories.headset import UniversalHeadset
from devices.brands.logitech.g733 import LogitechG733
from devices.brands.logitech.mouse import LogitechGMouse
from devices.brands.wraith.w1 import WraithW1


def requested_controls(profile):
    """Filter the same optional controls for manual, automatic and preview use."""
    disabled = set(profile.get("disabled_controls", []))
    headset = {k: v for k, v in (profile.get("g733") or {}).items()
               if k not in disabled and (k != "rgb_mode" or "rgb" not in disabled)}
    if not {"eq", "sidetone", "rgb_mode"}.intersection(headset):
        headset = {}
    mouse = {k: v for k, v in (profile.get("w1") or {}).items()
             if k not in disabled and v is not None}
    return disabled, headset, mouse


def select_rate(rates, requested):
    return max((hz for hz in rates if hz <= int(requested)), default=None)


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
        self.global_win_blocker = global_win_blocker or GLOBAL_WIN_BLOCKER

        self.lighting = lighting.Lighting(manager, config)
        self.temporary_id: str | None = None
        self._restore: ProfileRestore | None = None

    def end_temporary(self) -> list[str]:
        with self.manager.device_lock:
            restore, self._restore = self._restore, None
            self.temporary_id = None
            return restore.restore() if restore else []

    def preview(self, profile_id: str):
        """Use adapter metadata only. Do not initialize hardware or end a temporary profile."""
        with self.manager.device_lock:
            profile = self.config.get_profile(profile_id)
            if not profile or not valid_profile_options(profile):
                return {"ok": False, "error": "INVALID_PROFILE"}
            disabled, headset, mouse = requested_controls(profile)
            scene = self.config.get_all()["app"].get("lighting_sync", {})
            follow = scene.get("follow") and "rgb_mode" in headset
            rows = []

            def add(name, control, supported, value=None):
                status = "pending" if supported is None else "planned" if supported else "skip"
                rows.append(dict(name=name, control=control, status=status, value=value))

            for key, dev in self.manager.list_devices().items():
                hidpp = isinstance(dev, LogitechGMouse)
                info = dev.identity() if hidpp else dev.get_info()
                caps = info.capabilities
                if info.category == "headset":
                    for control in ("sidetone", "eq"):
                        if control in headset:
                            add(info.name, control, control in caps, headset[control] if control == "sidetone" else None)
                    if "rgb_mode" in headset and not follow:
                        add(info.name, "lighting", "rgb" in caps or "lighting" in caps)
                if follow and key in scene.get("ids", []):
                    add(info.name, "lighting", headset["rgb_mode"] in lighting.modes(dev))
                if info.category == "mouse":
                    if "polling_hz" in mouse:
                        if isinstance(dev, (LogitechGMouse, WraithW1)):
                            rates = dev.cached_polling_rates()
                        else:
                            rates = dev.polling_rates if "polling_rate" in caps else ()
                        rate = select_rate(rates, mouse["polling_hz"]) if rates else None
                        add(info.name, "polling_rate", None if rates is None else rate is not None, rate)
                    if "dpi_slot" in mouse:
                        add(info.name, "dpi_slot", "dpi_slot" in caps, mouse["dpi_slot"] + 1)

            keyboard = profile.get("keyboard") or {}
            if "win_key_lock" in keyboard and "win_key_lock" not in disabled:
                add("Windows", "game_mode", True, keyboard["win_key_lock"])
            if profile.get("output_volume") is not None:
                add("Windows", "output", True, profile["output_volume"])
            for exe, volume in profile.get("app_volumes", {}).items():
                add(exe, "output", None, volume)
            return {"ok": True, "rows": rows}

    def apply_profile(self, profile_id: str, *, temporary=False) -> dict[str, Any]:
        with self.manager.device_lock:
            profile = self.config.get_profile(profile_id)
            if not profile:
                error = f"Profil bulunamadı: {profile_id}"
                return {"ok": False, "error": error, "applied": [], "skipped": [], "errors": [error]}

            if not valid_profile_options(profile):
                return {"ok": False, "error": "INVALID_PROFILE", "applied": [], "skipped": [], "errors": ["INVALID_PROFILE"]}
            failed = self.end_temporary()
            if failed:
                return {"ok": False, "error": "PROFILE_RESTORE_FAILED", "errors": failed,
                        "applied": [], "skipped": []}
            rollback = ProfileRestore(self.manager) if temporary else None
            disabled, headset, mouse = requested_controls(profile)
            applied: list[str] = []

            skipped, errors = [], []

            def record(name, control, operation, persist=None, *, volume=None):
                try:
                    owner, undo = None, None
                    if rollback:
                        if control == "win_key_lock":
                            undo = partial(self.global_win_blocker.set_enabled, self.global_win_blocker.enabled)
                        elif control in ("volume", "output_volume"):
                            process = name if control == "volume" else None
                            levels = audio_manager.apply_temporary_volume(process, volume)
                            if levels:
                                undo = partial(audio_manager.restore_profile_volume, process, levels)
                        else:
                            owner = dev
                            undo = rollback.device_action(device_id, dev, control)
                        if undo is None:
                            skipped.append(f"{name} / {control}")
                            return
                    result = {"ok": True} if rollback and volume is not None else operation()
                    if result.get("unavailable"):
                        skipped.append(f"{name} / {control}")
                        return
                    if not result.get("ok"):
                        # A timeout can mean the write took effect but the read was late.
                        if rollback and owner is not None and str(result.get("error")).endswith("_NOT_CONFIRMED"):
                            rollback.steps.append((device_id, owner, control, undo))
                        errors.append(f"{name} / {control} ({result.get('error', 'HID_IO_FAILED')})")
                        return
                    if rollback:
                        rollback.steps.append((device_id if owner is not None else None, owner, control, undo))
                    elif persist:
                        persist(result)
                    if name not in applied:
                        applied.append(name)
                except Exception as exc:
                    errors.append(f"{name} / {control} ({exc})")

            scene = self.config.get_all()["app"].get("lighting_sync", {})
            follow = scene.get("follow") and "rgb_mode" in headset
            for device_id, dev in self.manager.list_devices().items():
                grouped = follow and device_id in scene["ids"] and lighting.modes(dev)
                try:
                    if not (grouped or (isinstance(dev, (LogitechG733, UniversalHeadset)) and headset)
                            or (isinstance(dev, (WraithW1, CompxMouse, AsusRogMouse, LogitechGMouse)) and mouse)):
                        continue
                    name = dev.get_info().name
                except Exception as exc:
                    errors.append(f"{device_id} / {exc}")
                    continue
                if isinstance(dev, (LogitechG733, UniversalHeadset)) and headset:
                    native = isinstance(dev, LogitechG733)
                    for key in ("sidetone", "eq"):
                        if key not in headset:
                            continue
                        if not dev.supports(key):
                            skipped.append(f"{name} / {key}")
                            continue
                        if native:
                            setter = dev.set_sidetone if key == "sidetone" else dev.set_eq_bands
                            persist = self.config.set_g733_sidetone if key == "sidetone" else self.config.set_g733_eq
                            record(name, key, lambda: setter(headset[key]),
                                   lambda r: persist(r["gains" if key == "eq" else key]))
                        else:
                            setter = dev.set_sidetone if key == "sidetone" else dev.set_eq
                            record(name, key, lambda: setter(headset[key]),
                                   lambda r: self.config.set_headset_setting(device_id, key, r[key]))
                    if "rgb_mode" in headset and not follow:
                        mode = headset["rgb_mode"]
                        bright = headset.get("brightness", 100)
                        top = headset.get("color_top", "#00e5ff")
                        if native:
                            for zone, color in ((1, top), (0, headset.get("color_bottom", "#7c3aed"))):
                                record(name, f"rgb-{zone}",
                                       lambda: dev.set_rgb_zone(zone, mode, color, bright, headset.get("speed", 2000)),
                                       lambda r: self.config.update_g733_rgb(zone, r["mode"], r["color"], r["brightness"], r["speed"]))
                        elif dev.supports("lighting"):
                            record(name, "lighting", lambda: dev.set_lighting(mode, top, bright),
                                   lambda r: self.config.set_headset_setting(device_id, "lighting", r["lighting"]))
                        else:
                            skipped.append(f"{name} / lighting")

                if grouped:
                    mode = headset["rgb_mode"]
                    if mode not in grouped:
                        skipped.append(f"{name} / {mode}")
                    else:
                        for control, op, save in lighting.operations(
                                self.config, device_id, dev, mode, headset.get("color_top", "#00e5ff"),
                                headset.get("brightness", 100), headset.get("speed", 2000)):
                            record(name, control, op, save)

                if isinstance(dev, (WraithW1, CompxMouse, AsusRogMouse, LogitechGMouse)) and mouse:
                    if isinstance(dev, WraithW1) and not dev.init_device():
                        errors.append(f"{name} / HID_READ_FAILED")
                        continue
                    if mouse.get("polling_hz") is not None:
                        supported = getattr(dev, "polling_rates", ())
                        if not isinstance(supported, (list, tuple, set)):
                            supported = getattr(dev.__class__, "polling_rates", ())
                        rate = select_rate(supported, mouse["polling_hz"])
                        if dev.supports("polling_rate") and rate is not None:
                            record(name, "polling_rate", lambda: dev.set_polling_rate(rate))
                        else:
                            skipped.append(f"{name} / polling_rate")
                    if mouse.get("dpi_slot") is not None:
                        if dev.supports("dpi_slot"):
                            record(name, "dpi_slot", lambda: dev.switch_dpi_slot(int(mouse["dpi_slot"])))
                        else:
                            skipped.append(f"{name} / dpi_slot")

            keyboard = profile.get("keyboard") or {}
            if "win_key_lock" in keyboard and "win_key_lock" not in disabled:
                target = bool(keyboard["win_key_lock"])
                record("Windows", "win_key_lock", lambda: {
                    "ok": bool(self.global_win_blocker.set_enabled(target)) == target,
                    "error": "HOOK_FAILED",
                })

            output = profile.get("output_volume")
            if output is not None:
                def set_output():
                    result = audio_manager.set_default_output_volume(output)
                    return {"ok": result.get("output_volume") == output}
                record("Windows", "output_volume", set_output, volume=output)
            for exe, level in profile.get("app_volumes", {}).items():
                record(exe, "volume", lambda: audio_manager.set_app_audio_volume(exe, level), volume=level)

            ok = bool(applied) and not errors
            if rollback:
                if ok:
                    self._restore = rollback
                    self.temporary_id = profile_id
                else:
                    errors.extend(rollback.restore())
            elif ok:
                self.config.set_app_setting("active_profile_id", profile_id)
            return {"ok": ok, "profile": profile, "applied": applied, "skipped": skipped,
                    "errors": errors, **({} if ok else {"error": ", ".join(errors) or "UNSUPPORTED"})}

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
        for key in ("disabled_controls", "output_volume", "app_volumes"):
            if key in updates or key in existing:
                updated[key] = updates.get(key, existing.get(key))
        if not valid_profile_options(updated):
            return {"ok": False, "error": "INVALID_PROFILE"}
        self.config.upsert_profile(updated)

        # If editing the currently active profile, re-apply immediately so changes take effect live
        if not self.temporary_id and self.config.get_all()["app"].get("active_profile_id") == profile_id:
            self.apply_profile(profile_id)

        return {"ok": True, "profile": updated}
