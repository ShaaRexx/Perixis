"""Short-lived undo actions for application-triggered profiles, never saved to disk."""
from __future__ import annotations

import logging
from functools import partial

from devices.brands.logitech.g733 import LogitechG733


class ProfileRestore:
    def __init__(self, manager):
        self.manager = manager
        self.steps = []
        self.snapshots = {}

    def device_action(self, device_id, dev, control):
        # Read each device once, even when one profile changes several controls.
        if device_id not in self.snapshots:
            self.snapshots[device_id] = dev.get_state()
        state = self.snapshots[device_id]
        if not state or state.get("error") or state.get("ok") is False:
            return None
        if control.startswith("rgb-"):
            zone = int(control[-1])
            rgb = state.get("rgb", {}).get(zone)
            if rgb:
                return partial(dev.set_rgb_zone, zone, rgb["mode"], rgb["color"],
                               rgb["brightness"], rgb["speed"])
        if control == "lightbar" and state.get("lightbar"):
            return partial(dev.set_lightbar, state["lightbar"])
        if control == "lighting" and state.get("lighting"):
            rgb = state["lighting"]
            return partial(dev.set_lighting, rgb["mode"], rgb["color"], rgb["brightness"])
        if control == "eq":
            value = state.get("eq")
            if isinstance(value, dict):
                value = value.get("gains") if value.get("available") else None
            if isinstance(value, list) and len(value) == 10:
                setter = dev.set_eq_bands if isinstance(dev, LogitechG733) else dev.set_eq
                return partial(setter, list(value))
        if control == "sidetone" and type(state.get(control)) is int:
            return partial(dev.set_sidetone, state[control])
        if control == "polling_rate" and state.get("polling_hz") in getattr(dev, "polling_rates", ()):
            return partial(dev.set_polling_rate, state["polling_hz"])
        if control == "dpi_slot" and type(state.get("active_dpi_slot")) is int:
            return partial(dev.switch_dpi_slot, state["active_dpi_slot"])
        return None

    def restore(self):
        failed = []
        for device_id, owner, control, undo in reversed(self.steps):
            if owner is not None and self.manager.get(device_id) is not owner:
                continue  # Never write a stale snapshot to a replacement device.
            try:
                result = undo()
                if isinstance(result, dict) and result.get("ok") is False:
                    failed.append(control)
            except Exception:
                logging.exception("Unable to restore %s", control)
                failed.append(control)
        self.steps.clear()
        self.snapshots.clear()
        return failed
