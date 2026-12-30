"""Background monitor for live battery tracking, auto-reapply, and automatic game profile switching."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable

import psutil

from core.config_manager import ConfigManager
from core.profiles import ProfileEngine
from core.scanner import DeviceManager
from devices.logitech_g733 import LogitechG733
from devices.wraith_w1 import WraithW1


class BackgroundMonitor:
    """Polls G733 battery/power state and watches running games for auto-profile switching."""

    def __init__(
        self,
        manager: DeviceManager,
        config: ConfigManager,
        profiles: ProfileEngine,
        on_tray_update: Callable[[str], None] | None = None,
        on_notify: Callable[[str, str], None] | None = None,
        on_batteries_update: Callable[[dict[str, Any], dict[str, Any]], None] | None = None,
        battery_interval_sec: int = 25,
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
        self._was_powered_on = False
        self._low_battery_notified = False
        self.latest_battery: dict[str, Any] = {}

        # Auto game profile tracking
        self._auto_switched_profile: str | None = None
        self._previous_profile_id: str | None = None
        self._detected_game_exe: str | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="PerixisMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def get_game_status(self) -> dict[str, Any]:
        return {
            "detected_game": self._detected_game_exe,
            "auto_profile_id": self._auto_switched_profile,
        }

    def apply_g733_saved_settings(self) -> dict[str, Any]:
        """Push saved RGB, Sidetone, and EQ from config.json to the G733."""
        dev = self.manager.get("logitech-g733")
        if not isinstance(dev, LogitechG733):
            return {"ok": False, "error": "Logitech G733 bağlı değil"}
        cfg = self.config.get_all()["g733"]
        return dev.apply_saved_config(cfg)

    def _poll_battery_once(self, is_first_run: bool = False) -> None:
        dev = self.manager.get("logitech-g733")
        if not isinstance(dev, LogitechG733):
            if self.on_tray_update:
                self.on_tray_update("Perixis — G733 bağlı değil")
            self._was_powered_on = False
            return

        try:
            bat = dev.get_battery()
        except Exception:
            bat = {"available": False, "percent": None, "charging": False}

        self.latest_battery = bat
        powered_on = bool(bat.get("available"))
        pct = bat.get("percent")
        charging = bool(bat.get("charging"))

        if self.on_tray_update:
            parts: list[str] = []
            if powered_on and pct is not None:
                suffix = " (Şarj)" if charging else ""
                parts.append(f"G733: %{pct}{suffix}")
            else:
                parts.append("G733: Kapalı")

            w1 = self.manager.get("wraith-w1")
            w1_st: dict[str, Any] = {}
            if isinstance(w1, WraithW1):
                w1_st = w1.read_status_report()
                if w1_st.get("battery_available") and w1_st.get("battery_percent") is not None:
                    w1_chg = " (Şarj)" if w1_st.get("charging") else ""
                    parts.append(f"W1: %{w1_st['battery_percent']}{w1_chg}")

            self.on_tray_update("Perixis — " + " · ".join(parts))

            if self.on_batteries_update:
                try:
                    self.on_batteries_update(bat, w1_st)
                except Exception:
                    pass

        app_cfg = self.config.get_all()["app"]

        if powered_on and (not self._was_powered_on or is_first_run):
            if app_cfg.get("auto_reapply", True):
                if not is_first_run:
                    time.sleep(1.5)
                try:
                    self.apply_g733_saved_settings()
                except Exception as exc:
                    print(f"[BackgroundMonitor] Auto-reapply failed: {exc}")

        self._was_powered_on = powered_on

        threshold = int(app_cfg.get("low_battery_threshold", 15))
        if powered_on and pct is not None:
            if charging or pct > threshold + 5:
                self._low_battery_notified = False
            elif pct <= threshold and not charging and not self._low_battery_notified:
                self._low_battery_notified = True
                if self.on_notify:
                    self.on_notify(
                        "Logitech G733 Düşük Pil",
                        f"Kulaklık pili %{pct} seviyesine düştü. Şarja takmanız önerilir.",
                    )

    def _poll_games_once(self) -> None:
        cfg = self.config.get_all()
        if not cfg["app"].get("auto_game_profiles", True):
            return

        # Build lowercase trigger map: exe_name -> profile
        trigger_map: dict[str, dict[str, Any]] = {}
        for p in cfg.get("profiles", []):
            for exe in p.get("exe_triggers", []):
                trigger_map[exe.lower()] = p

        if not trigger_map:
            return

        matched_profile: dict[str, Any] | None = None
        matched_exe: str | None = None
        try:
            for proc in psutil.process_iter(["name"]):
                pname = (proc.info.get("name") or "").lower()
                if pname in trigger_map:
                    matched_profile = trigger_map[pname]
                    matched_exe = proc.info.get("name")
                    break
        except Exception:
            return

        if matched_profile is not None:
            pid = matched_profile["id"]
            if self._auto_switched_profile != pid:
                # Remember previous profile so we can restore when the game exits
                if self._auto_switched_profile is None:
                    self._previous_profile_id = cfg["app"].get("active_profile_id", "default")
                self._auto_switched_profile = pid
                self._detected_game_exe = matched_exe
                self.profiles.apply_profile(pid)
                if self.on_notify and cfg["app"].get("osd_notifications", False):
                    self.on_notify(
                        f"Oyun Algılandı: {matched_exe}",
                        f"'{matched_profile['name']}' profili otomatik uygulandı.",
                    )
        else:
            # Game closed -> revert to previous profile
            if self._auto_switched_profile is not None:
                restore_id = self._previous_profile_id or "default"
                self._auto_switched_profile = None
                self._detected_game_exe = None
                self._previous_profile_id = None
                self.profiles.apply_profile(restore_id)
                if self.on_notify and cfg["app"].get("osd_notifications", False):
                    restored = self.config.get_profile(restore_id)
                    rname = restored["name"] if restored else "Varsayılan"
                    self.on_notify("Oyun Kapatıldı", f"'{rname}' profiline geri dönüldü.")

    def _loop(self) -> None:
        time.sleep(1.0)
        self._poll_battery_once(is_first_run=True)
        last_bat_ts = time.monotonic()

        while not self._stop_event.wait(self.game_interval_sec):
            self._poll_games_once()
            now = time.monotonic()
            if now - last_bat_ts >= self.battery_interval_sec:
                self._poll_battery_once(is_first_run=False)
                last_bat_ts = now
