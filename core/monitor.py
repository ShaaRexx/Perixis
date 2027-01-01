"""Background monitor for live multi-device battery tracking, auto-reapply, and automatic game profile switching."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

import psutil

from core.config_manager import ConfigManager
from core.battery_history import BatteryHistory
from core.display_power import DisplayPower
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
        return callback(*args, **kwargs)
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
        on_connections: Callable[[set[str]], None] | None = None,
    ):
        self.manager = manager
        self.config = config
        self.history = BatteryHistory(config.path.with_name("battery_history.json")) if isinstance(config, ConfigManager) else None
        self.profiles = profiles
        self.on_tray_update = on_tray_update
        self.on_notify = on_notify
        self.on_batteries_update = on_batteries_update
        self.battery_interval_sec = battery_interval_sec
        self.game_interval_sec = game_interval_sec

        self.on_connections = on_connections
        self._wake = threading.Event()
        self._usb_changed = threading.Event()
        self.display = DisplayPower(self._wake.set)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._was_g733_on = False
        self._low_battery_notified: set[str] = set()
        self.latest_batteries: list[dict[str, Any]] = []

        # Auto game profile tracking
        self._auto_switched_profile: str | None = None
        self._detected_game_exe: str | None = None
        self._detected_game_pid: int | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self.display.start()
        self._thread = threading.Thread(target=self._loop, name="PerixisMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.display.stop()
        self._stop_event.set()
        self._wake.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.2)
        if self.history:
            self.history.flush()
        if isinstance(self.profiles, ProfileEngine):
            self.profiles.lighting.display(False)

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
        reapply = None
        with self.manager.device_lock:
            app_cfg = self.config.get_all()["app"]
            default_threshold = int(app_cfg.get("low_battery_threshold", 15))
            rules = app_cfg.get("battery_rules", {})
            english = app_cfg.get("language") == "en"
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
                                reapply = dev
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
                        threshold = rules.get(dev_id, {}).get("threshold", default_threshold)
                        if charging or pct > threshold + 5:
                            self._low_battery_notified.discard(dev_id)
                        elif threshold and pct <= threshold and not charging and dev_id not in self._low_battery_notified:
                            self._low_battery_notified.add(dev_id)
                            if self.on_notify:
                                self.on_notify(
                                    f"{info.name} Low battery" if english else f"{info.name} Düşük Pil",
                                    f"Battery is at {pct}%." if english else f"Pil %{pct} seviyesine düştü. Şarja takmanız önerilir.",
                                )

                except Exception:
                    continue

        if self.history:
            completed = _guard_poll(self.history.record, batteries) or []
            for bat in batteries:
                if (bat["id"] in completed and self.on_notify
                        and rules.get(bat["id"], {}).get("full", False)):
                    _guard_poll(self.on_notify, bat["name"], "Fully charged" if english else "Şarj tamamlandı")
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

        # A receiver may need a moment to wake. Never sleep with the device lock held.
        if reapply is not None and (is_first_run or not self._stop_event.wait(1.5)):
            with self.manager.device_lock:
                if (self.manager.get("logitech-g733") is reapply and not self._stop_event.is_set()
                        and self.config.get_all()["app"].get("auto_reapply", True)):
                    _guard_poll(self.apply_g733_saved_settings)
                    if self.display.off and isinstance(self.profiles, ProfileEngine):
                        _guard_poll(self.profiles.lighting.display, True)

    def _poll_games_once(self) -> None:
        _guard_poll(self._check_games)

    def _check_games(self) -> None:
        cfg = self.config.get_all()
        if not cfg["app"].get("auto_game_profiles", True):
            self._end_game()
            return

        trigger_map: dict[str, dict[str, Any]] = {}
        for p in cfg.get("profiles", []):
            if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not isinstance(p.get("exe_triggers"), list):
                continue
            for exe in p["exe_triggers"]:
                if isinstance(exe, str) and exe:
                    trigger_map[exe.lower()] = p

        if not trigger_map:
            self._end_game()
            return

        # Fast path: if a game is already running, check ONLY its PID (zero process-table scan in-game!)
        if self._detected_game_pid is not None:
            current = trigger_map.get((self._detected_game_exe or "").lower())
            if current and current["id"] == self._auto_switched_profile:
                try:
                    if psutil.Process(self._detected_game_pid).name().lower() == self._detected_game_exe.lower():
                        return
                except psutil.Error:
                    pass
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
                if self.profiles.apply_profile(pid, temporary=True).get("ok") is False:
                    self._end_game()
                    return
                self._auto_switched_profile = pid
                self._detected_game_exe = matched_exe
                if self.on_notify and cfg["app"].get("osd_notifications", False):
                    english = cfg["app"].get("language") == "en"
                    self.on_notify(
                        f"App detected: {matched_exe}" if english else f"Uygulama algılandı: {matched_exe}",
                        f"Applied {matched_profile['name']}." if english else f"{matched_profile['name']} profili uygulandı.",
                    )
            self._detected_game_pid = matched_pid
        else:
            self._end_game()

    def _end_game(self):
        if self._auto_switched_profile is not None:
            failed = self.profiles.end_temporary()
            if failed:
                logging.warning("Could not restore profile controls: %s", failed)
        self._auto_switched_profile = self._detected_game_exe = None
        self._detected_game_pid = None

    def devices_changed(self) -> None:
        self._usb_changed.set()
        self._wake.set()

    def _wait(self, delay: float) -> bool:
        self._wake.wait(delay)
        return self._stop_event.is_set()

    def _restore_headset(self, device_id: str) -> None:
        """Replay only settings previously accepted by this model's driver."""
        with self.manager.device_lock:
            dev = self.manager.get(device_id)
            if not isinstance(dev, UniversalHeadset):
                return
            saved = self.config.get_headset_settings(device_id)
            if not saved or not self.config.get_all()["app"].get("auto_reapply", True):
                return
            for key, setter in (("sidetone", dev.set_sidetone), ("inactive_min", dev.set_inactive_time),
                                ("eq", dev.set_eq), ("surround_71", dev.set_surround_71),
                                ("lighting", dev.set_lighting)):
                if key not in saved or not dev.supports(key) or self._stop_event.is_set():
                    continue
                value = saved[key]
                if key == "lighting":
                    if not isinstance(value, dict) or not {"mode", "color", "brightness"} <= value.keys():
                        continue
                    result = _guard_poll(setter, value["mode"], value["color"], value["brightness"])
                else:
                    result = _guard_poll(setter, value)
                if not result or not result.get("ok"):
                    logging.warning("Could not restore %s for %s", key, device_id)

    def _refresh_connections(self) -> bool:
        changed = self.manager.refresh_connections()
        if not changed:
            return False
        self._low_battery_notified.difference_update(changed)
        if "logitech-g733" in changed:
            self._was_g733_on = False
        for device_id in changed:
            _guard_poll(self._restore_headset, device_id)
        if isinstance(self.profiles, ProfileEngine):
            _guard_poll(self.profiles.lighting.reconnect, changed)
        if self.on_connections:
            _guard_poll(self.on_connections, changed)
        return True

    def _loop(self) -> None:
        time.sleep(1.0)
        if self._stop_event.is_set():
            return
        lights = self.profiles.lighting if isinstance(self.profiles, ProfileEngine) else None
        if lights:
            _guard_poll(lights.reconnect)
        _guard_poll(self._poll_battery_once, is_first_run=True)
        was_off = False
        # Independent deadlines avoid rounding a 20 s battery interval up to 24 s.
        next_game = time.monotonic() + self.game_interval_sec
        next_battery = time.monotonic() + self.battery_interval_sec
        # One composite USB peripheral can generate many notifications in a burst.
        # Share this worker with battery polling so device handles are never polled concurrently.
        pending = float("inf")
        while not self._wait(max(0, min(next_game, next_battery, pending) - time.monotonic())):
            if self._wake.is_set():
                self._wake.clear()
                if self._usb_changed.is_set():
                    self._usb_changed.clear()
                    pending = time.monotonic() + 0.55
            previous_profile = self.profiles.temporary_id if lights else None
            refreshed = False
            if time.monotonic() >= pending:
                pending = float("inf")
                if _guard_poll(self._refresh_connections):
                    refreshed = True
                    next_battery = time.monotonic()
            if time.monotonic() >= next_game:
                _guard_poll(self._poll_games_once)
                next_game = time.monotonic() + self.game_interval_sec
            if time.monotonic() >= next_battery:
                _guard_poll(self._poll_battery_once, is_first_run=False)
                next_battery = time.monotonic() + self.battery_interval_sec
            if lights:
                off = self.display.off
                if off != was_off or (off and (refreshed or previous_profile != self.profiles.temporary_id)):
                    _guard_poll(lights.display, off)
                was_off = off
