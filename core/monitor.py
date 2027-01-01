"""Background monitor for live multi-device battery tracking, auto-reapply, and automatic game profile switching."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

import psutil

from core.config_manager import ConfigManager
from core.profiles import ProfileEngine
from core.scanner import DeviceManager
from devices.brands.asus.mouse import AsusRogMouse
from devices.protocols.compx import CompxMouse
from devices.categories.gamepad import UniversalGamepad
from devices.categories.headset import UniversalHeadset
from devices.brands.logitech.g733 import LogitechG733
from devices.brands.logitech.mouse import LogitechGMouse
from devices.brands.wraith.w1 import WraithW1


def _guard_poll(callback, *args, **kwargs):
    try:
        callback(*args, **kwargs)
    except Exception:
        logging.exception("BackgroundMonitor: %s", callback)


class BackgroundMonitor:
    """Polls battery/power state for all wireless peripherals and watches running games for auto-profile switching."""

    def __init__(
        self,
        manager: DeviceManager,
        config: ConfigManager,
        profiles: ProfileEngine,
        on_tray_update: Callable[[str], None] | None = None,
        on_notify: Callable[[str, str], None] | None = None,
        on_batteries_update: Callable[[list[dict[str, Any]]], None] | None = None,
        battery_interval_sec: int = 20,
        game_interval_sec: int = 5,
    ):
        self.manager = manager
        self.config = config
        self.profiles = profiles
        self.on_tray_update = on_tray_update
        self.on_notify = on_notify
        self.on_batteries_update = on_batteries_update
        self.battery_interval_sec = battery_interval_sec
        self.game_interval_sec = game_interval_sec

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._was_g733_on = False
        self._low_battery_notified: set[str] = set()
        self.latest_batteries: list[dict[str, Any]] = []

        # Auto game profile tracking
        self._auto_switched_profile: str | None = None
        self._previous_profile_id: str | None = None
        self._detected_game_exe: str | None = None
        self._detected_game_pid: int | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="PerixisMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.2)

    def get_game_status(self) -> dict[str, Any]:
        return {
            "detected_game": self._detected_game_exe,
            "auto_profile_id": self._auto_switched_profile,
        }

    def apply_g733_saved_settings(self) -> dict[str, Any]:
        """Push saved RGB, Sidetone, and EQ from config.json to the G733."""
        with self.manager.device_lock:
            dev = self.manager.get("logitech-g733")
            if not isinstance(dev, LogitechG733):
                return {"ok": False, "error": "Logitech G733 bağlı değil"}
            cfg = self.config.get_all()["g733"]
            return dev.apply_saved_config(cfg)

    def _poll_battery_once(self, is_first_run: bool = False) -> None:
        _guard_poll(self._collect_batteries, is_first_run)

    def _collect_batteries(self, is_first_run: bool) -> None:
        with self.manager.device_lock:
            app_cfg = self.config.get_all()["app"]
            threshold = int(app_cfg.get("low_battery_threshold", 15))
            batteries: list[dict[str, Any]] = []
            tooltip_parts: list[str] = []

            for dev_id, dev in self.manager.list_devices().items():
                if self._stop_event.is_set():
                    return
                try:
                    info = dev.get_info()
                    bat: dict[str, Any] = {"available": False, "percent": None, "charging": False}

                    if isinstance(dev, LogitechG733):
                        bat = dev.get_battery()
                        powered_on = bool(bat.get("available"))
                        if powered_on and (not self._was_g733_on or is_first_run):
                            if app_cfg.get("auto_reapply", True):
                                if not is_first_run:
                                    if self._stop_event.wait(1.5):
                                        return
                                try:
                                    self.apply_g733_saved_settings()
                                except Exception as exc:
                                    print(f"[BackgroundMonitor] Auto-reapply failed: {exc}")
                        self._was_g733_on = powered_on
                    elif isinstance(dev, (WraithW1, UniversalHeadset, LogitechGMouse, CompxMouse, AsusRogMouse, UniversalGamepad)):
                        bat = dev.get_battery()
                    else:
                        continue
                    pct = bat.get("percent")
                    avail = bool(bat.get("available")) and type(pct) in (int, float) and 0 <= pct <= 100
                    charging = bool(bat.get("charging"))

                    batteries.append(
                        {
                            "id": dev_id,
                            "name": info.name,
                            "category": info.category,
                            "available": avail,
                            "percent": pct if avail else None,
                            "charging": charging,
                            "voltage_mv": bat.get("voltage_mv"),
                        }
                    )

                    short_name = info.name.replace("Logitech ", "").replace(" Freestyle", "")
                    if avail:
                        suffix = " ⚡" if charging else ""
                        tooltip_parts.append(f"{short_name}: %{pct}{suffix}")
                        # Low battery check per device
                        if charging or pct > threshold + 5:
                            self._low_battery_notified.discard(dev_id)
                        elif pct <= threshold and not charging and dev_id not in self._low_battery_notified:
                            self._low_battery_notified.add(dev_id)
                            if self.on_notify:
                                self.on_notify(
                                    f"{info.name} Düşük Pil",
                                    f"Pil %{pct} seviyesine düştü. Şarja takmanız önerilir.",
                                )

                except Exception:
                    continue

        self.latest_batteries = batteries

        if self.on_tray_update:
            if tooltip_parts:
                _guard_poll(self.on_tray_update, "Perixis — " + " · ".join(tooltip_parts))
            else:
                _guard_poll(self.on_tray_update, "Perixis — Ekipman Kontrol Merkezi")

        if self.on_batteries_update:
            try:
                self.on_batteries_update(batteries)
            except Exception:
                pass

    def _poll_games_once(self) -> None:
        _guard_poll(self._check_games)

    def _check_games(self) -> None:
        cfg = self.config.get_all()
        if not cfg["app"].get("auto_game_profiles", True):
            return

        trigger_map: dict[str, dict[str, Any]] = {}
        for p in cfg.get("profiles", []):
            if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not isinstance(p.get("exe_triggers"), list):
                continue
            for exe in p["exe_triggers"]:
                if isinstance(exe, str) and exe:
                    trigger_map[exe.lower()] = p

        if not trigger_map:
            return

        # Fast path: if a game is already running, check ONLY its PID (zero process-table scan in-game!)
        if self._detected_game_pid is not None:
            if psutil.pid_exists(self._detected_game_pid):
                return
            self._detected_game_pid = None

        matched_profile: dict[str, Any] | None = None
        matched_exe: str | None = None
        matched_pid: int | None = None
        try:
            for proc in psutil.process_iter(["pid", "name"]):
                pname = (proc.info.get("name") or "").lower()
                if pname in trigger_map:
                    matched_profile = trigger_map[pname]
                    matched_exe = proc.info.get("name")
                    matched_pid = proc.info.get("pid")
                    break
        except Exception:
            return

        if matched_profile is not None:
            pid = matched_profile["id"]
            if self._auto_switched_profile != pid:
                if self._auto_switched_profile is None:
                    self._previous_profile_id = cfg["app"].get("active_profile_id", "default")
                if self.profiles.apply_profile(pid).get("ok") is False:
                    return
                self._auto_switched_profile = pid
                self._detected_game_exe = matched_exe
                if self.on_notify and cfg["app"].get("osd_notifications", False):
                    self.on_notify(
                        f"Oyun Algılandı: {matched_exe}",
                        f"'{matched_profile['name']}' profili otomatik uygulandı.",
                    )
            self._detected_game_pid = matched_pid
        else:
            if self._auto_switched_profile is not None:
                restore_id = self._previous_profile_id or "default"
                if self.profiles.apply_profile(restore_id).get("ok") is False:
                    return
                self._auto_switched_profile = None
                self._detected_game_exe = None
                self._detected_game_pid = None
                self._previous_profile_id = None
                if self.on_notify and cfg["app"].get("osd_notifications", False):
                    restored = self.config.get_profile(restore_id)
                    rname = restored["name"] if restored else "Varsayılan"
                    self.on_notify("Oyun Kapatıldı", f"'{rname}' profiline geri dönüldü.")

    def _loop(self) -> None:
        time.sleep(1.0)
        if self._stop_event.is_set():
            return
        _guard_poll(self._poll_battery_once, is_first_run=True)
        # Independent deadlines avoid rounding a 20 s battery interval up to 24 s.
        next_game = time.monotonic() + self.game_interval_sec
        next_battery = time.monotonic() + self.battery_interval_sec
        while not self._stop_event.wait(max(0, min(next_game, next_battery) - time.monotonic())):
            if time.monotonic() >= next_game:
                _guard_poll(self._poll_games_once)
                next_game = time.monotonic() + self.game_interval_sec
            if time.monotonic() >= next_battery:
                _guard_poll(self._poll_battery_once, is_first_run=False)
                next_battery = time.monotonic() + self.battery_interval_sec
