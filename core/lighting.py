"""One-shot hardware lighting scenes. No frame timer or extra device reads."""
from functools import partial
import logging
import re

from devices.brands.logitech.g733 import LogitechG733
from devices.categories.gamepad import UniversalGamepad
from devices.categories.headset import UniversalHeadset

STATIC = ("fixed", "off")
EFFECTS = (*STATIC, "breathing", "cycle")


def modes(dev):
    if isinstance(dev, LogitechG733):
        return EFFECTS
    if isinstance(dev, UniversalHeadset) and not dev.single_color_hex and dev.supports("lighting"):
        return STATIC if dev.family == "corsair_void" else EFFECTS
    if isinstance(dev, UniversalGamepad) and dev.usb_output and dev.supports("lightbar"):
        return STATIC
    return ()


def valid_scene(scene):
    if not isinstance(scene, dict) or set(scene) != {"ids", "mode", "color", "brightness", "sleep", "follow"}:
        return False
    ids = scene["ids"]
    return (isinstance(ids, list) and len(ids) <= 64 and all(isinstance(k, str) and 0 < len(k) <= 256 for k in ids)
            and len(set(ids)) == len(ids) and scene["mode"] in EFFECTS and isinstance(scene["color"], str)
            and bool(re.fullmatch("#[0-9a-fA-F]{6}", scene["color"]))
            and type(scene["brightness"]) is int and 1 <= scene["brightness"] <= 100
            and type(scene["sleep"]) is bool and type(scene["follow"]) is bool)


def scaled(color, brightness):
    return "#" + "".join(f"{round(int(color[i:i+2], 16) * brightness / 100):02x}" for i in (1, 3, 5))


def operations(config, key, dev, mode, color, bright, speed=2000):
    """Share driver dispatch and success-only persistence with the profile engine."""
    if isinstance(dev, LogitechG733):
        def save(r):
            config.update_g733_rgb(r["zone"], r["mode"], r["color"], r["brightness"], r["speed"])
        for zone in (1, 0):
            yield f"rgb-{zone}", partial(dev.set_rgb_zone, zone, mode, color, bright, speed), save
    elif isinstance(dev, UniversalGamepad):
        value = "#000000" if mode == "off" else scaled(color, bright)
        yield "lightbar", partial(dev.set_lightbar, value), lambda r: save_bar(config, key, r["color"])
    else:
        if dev.family == "corsair_void":
            color, bright = scaled(color, bright), 100
        yield "lighting", partial(dev.set_lighting, mode, color, bright), (
            lambda r: config.set_headset_setting(key, "lighting", r["lighting"]))


def save_bar(config, key, color):
    saved = config.get_all()["app"].get("lightbars", {})
    config.set_app_setting("lightbars", {**saved, key: color})


class Lighting:
    def __init__(self, manager, config):
        self.manager = manager
        self.config = config
        self.dark = {}

    def overview(self, app, power):
        targets = [{"id": k, "name": d.get_info().name, "modes": effects}
                   for k, d in self.manager.list_devices().items() if (effects := modes(d))]
        return {"targets": targets, "scene": app.get("lighting_sync"), "power": power}

    def apply(self, scene):
        with self.manager.device_lock:
            if not valid_scene(scene):
                return {"ok": False}
            targets = {k: self.manager.get(k) for k in scene["ids"]}
            if any(scene["mode"] not in modes(dev) for dev in targets.values()):
                return {"ok": False}
            failed = []
            for key, dev in targets.items():
                try:
                    for _, write, save in operations(self.config, key, dev, scene["mode"],
                                                     scene["color"], scene["brightness"]):
                        result = write()
                        if not result.get("ok"):
                            failed.append(key)
                            break
                        save(result)
                except Exception:
                    logging.exception("Lighting failed for %s", key)
                    failed.append(key)
            if not failed:
                self.config.set_app_setting("lighting_sync", scene)
            return {"ok": not failed, "failed": failed}

    def reconnect(self, keys=None):
        with self.manager.device_lock:
            app = self.config.get_all()["app"]
            if not app.get("auto_reapply", True):
                return
            scene = app.get("lighting_sync", {})
            for key in scene.get("ids", []):
                if keys is not None and key not in keys:
                    continue
                dev = self.manager.get(key)
                if not modes(dev):
                    continue
                if isinstance(dev, UniversalGamepad):
                    color = app.get("lightbars", {}).get(key)
                    if color:
                        dev.set_lightbar(color)
                elif keys is None and isinstance(dev, UniversalHeadset):
                    rgb = self.config.get_headset_settings(key).get("lighting")
                    if rgb:
                        dev.set_lighting(rgb["mode"], rgb["color"], rgb["brightness"])

    def display(self, off):
        """Blank only opted-in lights. Keep logical driver state for profile rollback."""
        with self.manager.device_lock:
            if off:
                scene = self.config.get_all()["app"].get("lighting_sync", {})
                if not scene.get("sleep"):
                    return
                for key in scene["ids"]:
                    dev = self.manager.get(key)
                    if modes(dev):
                        self.dark[key] = dev
                        self._toggle(dev, True)
            else:
                for key, dev in self.dark.items():
                    if self.manager.get(key) is dev:
                        self._toggle(dev, False)
                self.dark.clear()

    @staticmethod
    def _toggle(dev, off):
        try:
            if isinstance(dev, LogitechG733):
                for zone, rgb in list(dev._last_rgb.items()):
                    try:
                        dev.set_rgb_zone(zone, "off" if off else rgb["mode"], rgb["color"],
                                         rgb["brightness"], rgb["speed"])
                    finally:
                        dev._last_rgb[zone] = rgb
            elif isinstance(dev, UniversalGamepad):
                color = dev._last_lightbar
                try:
                    dev.set_lightbar("#000000" if off else color)
                finally:
                    dev._last_lightbar = color
            else:
                rgb = dev._lighting
                try:
                    dev.set_lighting("off" if off else rgb["mode"], rgb["color"], rgb["brightness"])
                finally:
                    dev._lighting = rgb
        except Exception:
            logging.exception("Display lighting switch failed")
