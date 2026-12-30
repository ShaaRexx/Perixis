"""Universal device registry, catalog loader, and unknown USB HID discovery for Perixis."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import hid

from core.catalog_updater import load_effective_catalog
from core.config_manager import ConfigManager
from core.device_base import BaseDevice
from devices.compx_mouse import CompxMouse
from devices.gamepad_family import UniversalGamepad
from devices.generic_keyboard import GamepowerKeyboard
from devices.generic_usb import GenericUSBDevice, probe_usb_protocol
from devices.headset_family import UniversalHeadset
from devices.logitech_g733 import HIDPP_USAGE, HIDPP_USAGE_PAGE, LogitechG733
from devices.logitech_mouse import LogitechGMouse
from devices.wraith_w1 import WraithW1

# Primary native device adapters
ADAPTER_CLASSES: list[type[BaseDevice]] = [
    LogitechG733,
    WraithW1,
    GamepowerKeyboard,
]

# Virtual / internal system VIDs to hide from unknown peripheral discovery
IGNORED_VIDS = {0x0000, 0x045E, 0x048D, 0x0B05, 0x2808, 0x8087, 0x1022}


def _load_catalog() -> list[dict[str, Any]]:
    return load_effective_catalog().get("devices", [])


class DeviceManager:
    """Discovers built-in, catalog-defined, and manually added USB peripherals."""

    def __init__(self, config: ConfigManager | None = None) -> None:
        self.config = config
        self.devices: dict[str, BaseDevice] = {}
        self.catalog: list[dict[str, Any]] = _load_catalog()

    def scan(self) -> list[dict[str, Any]]:
        """Re-scan USB HID bus and instantiate adapters for all detected devices."""
        self.close_all()
        found: list[dict[str, Any]] = []
        claimed_pairs: set[tuple[int, int]] = set()

        # 1. Native dedicated adapters
        for adapter_cls in ADAPTER_CLASSES:
            try:
                dev = adapter_cls.detect()
                if dev is not None:
                    info = dev.get_info()
                    self.devices[info.id] = dev
                    claimed_pairs.add((info.vendor_id, info.product_id))
                    found.append(info.to_dict())
            except Exception as exc:
                print(f"[DeviceManager] Error detecting {adapter_cls.__name__}: {exc}")

        # 1b. Multi-brand protocol families (SteelSeries/HyperX/Corsair/Razer headsets, Logitech G mice, Compx/WebHID mice, Gamepads)
        for family_cls in (UniversalHeadset, LogitechGMouse, CompxMouse, UniversalGamepad):
            try:
                for dev in family_cls.detect_all():
                    info = dev.get_info()
                    if (info.vendor_id, info.product_id) in claimed_pairs or info.id in self.devices:
                        dev.close()
                        continue
                    self.devices[info.id] = dev
                    claimed_pairs.add((info.vendor_id, info.product_id))
                    found.append(info.to_dict())
            except Exception as exc:
                print(f"[DeviceManager] Error detecting {family_cls.__name__}: {exc}")

        # Enumerate connected HID pairs once for catalog & custom devices
        all_hid = hid.enumerate()
        connected_pairs = {(d["vendor_id"], d["product_id"]) for d in all_hid}

        # 2. Catalog-driven devices (e.g. other Logitech G headsets & mice)
        for entry in self.catalog:
            vid = int(entry["vid"], 16)
            for pid_hex in entry.get("pids", []):
                pid = int(pid_hex, 16)
                if (vid, pid) in claimed_pairs or (vid, pid) not in connected_pairs:
                    continue
                if entry["id"] in self.devices:
                    continue
                dev_obj: BaseDevice
                if entry.get("protocol") == "logitech_hidpp_headset":
                    match = next(
                        (
                            d for d in all_hid
                            if d["vendor_id"] == vid
                            and d["product_id"] == pid
                            and d["usage_page"] == HIDPP_USAGE_PAGE
                            and d["usage"] == HIDPP_USAGE
                        ),
                        None,
                    )
                    if match:
                        dev_obj = LogitechG733(hid_path=match["path"], product_id=pid)
                    else:
                        dev_obj = GenericUSBDevice(
                            entry["id"], entry["name"], entry["brand"], entry["category"], vid, pid, entry["protocol"]
                        )
                else:
                    dev_obj = GenericUSBDevice(
                        entry["id"], entry["name"], entry["brand"], entry["category"], vid, pid, entry.get("protocol", "generic")
                    )
                self.devices[entry["id"]] = dev_obj
                claimed_pairs.add((vid, pid))
                found.append(dev_obj.get_info().to_dict())

        # 3. User's manually added custom devices
        if self.config is not None:
            for cdev in self.config.get_custom_devices():
                try:
                    vid = int(str(cdev["vid"]), 16)
                    pid = int(str(cdev["pid"]), 16)
                except Exception:
                    continue
                if (vid, pid) in claimed_pairs or (vid, pid) not in connected_pairs:
                    continue
                dev_obj = GenericUSBDevice(
                    device_id=cdev["id"],
                    name=cdev["name"],
                    brand=cdev.get("brand", "USB"),
                    category=cdev.get("category", "other"),
                    vendor_id=vid,
                    product_id=pid,
                    protocol=cdev.get("protocol", "generic"),
                )
                self.devices[cdev["id"]] = dev_obj
                claimed_pairs.add((vid, pid))
                found.append(dev_obj.get_info().to_dict())

        return found

    def discover_unknown_devices(self) -> list[dict[str, Any]]:
        """List connected USB HID peripherals not yet claimed by Perixis."""
        known_pairs = {
            (d.get_info().vendor_id, d.get_info().product_id)
            for d in self.devices.values()
        }
        # Also ignore Logitech G HUB virtual keyboard (046D:C232)
        known_pairs.add((0x046D, 0xC232))

        grouped: dict[tuple[int, int], dict[str, Any]] = {}
        for d in hid.enumerate():
            vid = d["vendor_id"]
            pid = d["product_id"]
            if vid in IGNORED_VIDS or (vid, pid) in known_pairs:
                continue
            key = (vid, pid)
            if key not in grouped:
                grouped[key] = {
                    "vid": f"0x{vid:04X}",
                    "pid": f"0x{pid:04X}",
                    "vid_int": vid,
                    "pid_int": pid,
                    "product": (d.get("product_string") or "").strip() or f"USB Cihaz ({vid:04X}:{pid:04X})",
                    "manufacturer": (d.get("manufacturer_string") or "").strip() or "Bilinmeyen Marka",
                    "interface_count": 0,
                }
            grouped[key]["interface_count"] += 1

        results: list[dict[str, Any]] = []
        for item in grouped.values():
            probe = probe_usb_protocol(item["vid_int"], item["pid_int"])
            results.append(
                {
                    "vid": item["vid"],
                    "pid": item["pid"],
                    "product": item["product"],
                    "manufacturer": item["manufacturer"],
                    "interface_count": item["interface_count"],
                    "protocol_guess": probe.get("protocol_guess"),
                    "protocol_label": probe.get("protocol_label"),
                    "category_guess": probe.get("category_guess"),
                    "interfaces": probe.get("interfaces", []),
                }
            )
        return results

    def get(self, device_id: str) -> BaseDevice | None:
        return self.devices.get(device_id)

    def close_all(self) -> None:
        for dev in self.devices.values():
            try:
                dev.close()
            except Exception:
                pass
        self.devices.clear()
