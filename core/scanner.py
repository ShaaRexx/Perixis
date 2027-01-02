"""Universal device registry, catalog loader, and unknown USB HID discovery for Perixis."""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path
from typing import Any

import hid

from core.catalog_updater import APP_VERSION, load_effective_catalog
from core.config_manager import ConfigManager
from core.device_base import BaseDevice
from devices.brands.asus.mouse import AsusRogMouse
from devices.protocols.compx import CompxMouse
from devices.categories.gamepad import UniversalGamepad
from devices.brands.gamepower.keyboard import GamepowerKeyboard
from devices.generic.usb import GenericUSBDevice, classify_hid_category, probe_usb_protocol
from devices.categories.headset import UniversalHeadset
from devices.brands.logitech.g733 import LogitechG733
from devices.brands.logitech.mouse import LogitechGMouse
from devices.brands.wraith.w1 import WraithW1

# Primary native device adapters
ADAPTER_CLASSES: list[type[BaseDevice]] = [
    LogitechG733,
    WraithW1,
    GamepowerKeyboard,
]

# Virtual / internal system & laptop controller VIDs to hide from peripheral detection
IGNORED_VIDS = {
    0x0000,
    0x045E,  # Microsoft virtual / ACPI (Xbox controllers handled earlier by UniversalGamepad)
    0x048D,  # ITE Tech (Monster / Clevo / TongFang / ASUS / Lenovo / Acer laptop EC & backlight)
    0x04F3,  # ELAN Microelectronics (laptop touchpads & touchscreens)
    0x06CB,  # Synaptics (laptop touchpads)
    0x044E,  # Alps Electric (laptop touchpads)
    0x27C6,  # Goodix (laptop fingerprint & touch)
    0x2808,  # FocalTech (laptop touchpads)
    0x04F2,  # Chicony (internal laptop webcams / sensors)
    0x13D3,  # IMC Networks (internal laptop cameras / BT)
    0x8087,  # Intel internal sensors / ISH
    0x8086,  # Intel internal HID
    0x1022,  # AMD internal sensors
}

# Known internal laptop / motherboard VID:PID pairs (ASUS ROG/TUF, MSI, Lenovo, HP, Acer, Dell)
IGNORED_INTERNAL_PAIRS: set[tuple[int, int]] = {
    # ASUS ROG / TUF laptop internal I2C / N-Key / Aura controllers
    (0x0B05, 0x19B6),
    (0x0B05, 0x1866),
    (0x0B05, 0x1869),
    (0x0B05, 0x1854),
    (0x0B05, 0x18C6),
    (0x0B05, 0x193B),
    (0x0B05, 0x1A30),
    (0x0B05, 0x18F3),
    (0x0B05, 0x19AF),
    # MSI laptop / motherboard Mystic Light & EC controllers
    (0x1462, 0x7C95),
    (0x1462, 0x1562),
    (0x1462, 0x3FA4),
    # Logitech G HUB virtual keyboard
    (0x046D, 0xC232),
}

# Internal laptop / motherboard HID name substrings (all brands: ASUS, MSI, Monster, Lenovo, HP, Acer, Dell, etc.)
INTERNAL_NAME_KEYWORDS: tuple[str, ...] = (
    "hidi2c",
    "i2c hid",
    "hid over i2c",
    "touchpad",
    "touch screen",
    "touchscreen",
    "trackpad",
    "trackpoint",
    "precision touch",
    "fingerprint",
    "biometric",
    "elan",
    "synaptics",
    "alps",
    "goodix",
    "ite device",
    "aura led",
    "mystic light",
    "rgb fusion",
    "polychrome",
    "motherboard",
    "mainboard",
    "ec controller",
    "embedded controller",
    "system control",
    "acpi",
    "lid switch",
    "power button",
    "converted portable",
    "sensor hub",
    "hid sensor",
    "ambient light",
    "accelerometer",
    "gyroscope",
    "asus n-key",
    "n-key device",
    "laptop keyboard",
    "internal keyboard",
    "integrated camera",
    "ir camera",
)

# Windows HID device-path markers that exclusively belong to internal I2C / ACPI / motherboard buses
INTERNAL_PATH_MARKERS: tuple[str, ...] = (
    "hidi2c",
    "hid#acpi",
    "hid#ven_",
    "hid#asue",
    "hid#elan",
    "hid#syn",
    "hid#msft",
    "hid#int",
    "hid#alps",
    "hid#gxd",
    "hid#ftcs",
    "hid#dell",
    "hid#len",
    "hid#cust",
)


def is_internal_laptop_hid(vid: int, pid: int, ifaces: list[dict[str, Any]]) -> bool:
    """Return True if a HID device is an internal laptop/motherboard component rather than an external peripheral."""
    if vid in IGNORED_VIDS or (vid, pid) in IGNORED_INTERNAL_PAIRS:
        return True

    for iface in ifaces:
        # hidapi bus_type: 1=USB, 2=Bluetooth, 3=I2C, 4=SPI -> I2C/SPI are always internal laptop buses
        if iface.get("bus_type") in (3, 4):
            return True
        raw_path = iface.get("path") or b""
        path_str = (
            raw_path.decode("utf-8", errors="ignore")
            if isinstance(raw_path, (bytes, bytearray))
            else str(raw_path)
        ).lower()
        if any(marker in path_str for marker in INTERNAL_PATH_MARKERS):
            return True

        prod = (iface.get("product_string") or "").lower()
        mfr = (iface.get("manufacturer_string") or "").lower()
        combined = f"{mfr} {prod}"
        if any(kw in combined for kw in INTERNAL_NAME_KEYWORDS):
            return True

    return False

# Smart Brand Auto-Detection: 65+ global, Wraith Esports, boutique & Turkey-popular peripheral brands
KNOWN_BRAND_KEYWORDS: list[tuple[str, str]] = [
    # Wraith Esports & Boutique Esports
    ("wraith", "Wraith"),
    ("atk", "ATK"),
    ("vxe", "VXE / VGN"),
    ("vgn", "VGN"),
    ("scyrox", "Scyrox"),
    ("lamzu", "Lamzu"),
    ("wlmouse", "WLmouse"),
    ("ninjutso", "Ninjutso"),
    ("pulsar", "Pulsar"),
    ("darmoshark", "Darmoshark"),
    ("waizowl", "Waizowl"),
    ("zaopin", "Zaopin"),
    ("madlions", "Madlions"),
    ("drunkdeer", "DrunkDeer"),
    ("endgame", "Endgame Gear"),
    ("arbiter", "Arbiter Studio"),
    ("polar 65", "Arbiter Studio"),
    ("polar 75", "Arbiter Studio"),
    ("chilkey", "Chilkey"),
    ("melgeek", "MelGeek"),
    ("nuphy", "NuPhy"),
    ("wooting", "Wooting"),
    ("luminkey", "Luminkey"),
    ("gravastar", "Gravastar"),
    ("pwnage", "Pwnage"),
    ("vaxee", "Vaxee"),
    ("finalmouse", "Finalmouse"),
    ("g-wolves", "G-Wolves"),
    ("gwolves", "G-Wolves"),
    # Global Big Gaming Brands (ASUS ROG/TUF, ZOWIE, Elgato, MSI, ROCCAT, Astro, JBL, EPOS, etc.)
    ("rog ", "ASUS ROG"),
    ("asus rog", "ASUS ROG"),
    ("tuf gaming", "ASUS TUF"),
    ("asus tuf", "ASUS TUF"),
    ("harpe ace", "ASUS ROG"),
    ("gladius", "ASUS ROG"),
    ("keris", "ASUS ROG"),
    ("chakram", "ASUS ROG"),
    ("spatha", "ASUS ROG"),
    ("strix impact", "ASUS ROG"),
    ("strix flare", "ASUS ROG"),
    ("strix scope", "ASUS ROG"),
    ("strix go", "ASUS ROG"),
    ("rog delta", "ASUS ROG"),
    ("rog pelta", "ASUS ROG"),
    ("rog fusion", "ASUS ROG"),
    ("rog theta", "ASUS ROG"),
    ("azoth", "ASUS ROG"),
    ("falchion", "ASUS ROG"),
    ("neptune", "ATK"),
    ("mercury", "ATK"),
    ("siren", "VXE"),
    ("bigbig won", "BigBig Won"),
    ("zd gaming", "ZD Gaming"),
    ("steelseries", "SteelSeries"),
    ("hyperx", "HyperX"),
    ("corsair", "Corsair"),
    ("razer", "Razer"),
    ("logitech", "Logitech"),
    ("zowie", "ZOWIE / BenQ"),
    ("benq", "ZOWIE / BenQ"),
    ("elgato", "Elgato"),
    ("msi ", "MSI"),
    ("roccat", "ROCCAT"),
    ("turtle beach", "Turtle Beach"),
    ("astro ", "Astro"),
    ("jbl quantum", "JBL Quantum"),
    ("epos", "EPOS / Sennheiser"),
    ("sennheiser", "EPOS / Sennheiser"),
    ("beyerdynamic", "Beyerdynamic"),
    ("shure", "Shure"),
    ("yeti", "Blue"),
    ("glorious", "Glorious"),
    ("fifine", "Fifine"),
    # Keyboards & Controllers
    ("royal kludge", "Royal Kludge"),
    ("monsgeek", "MonsGeek"),
    ("ducky", "Ducky"),
    ("varmilo", "Varmilo"),
    ("keychron", "Keychron"),
    ("lemokey", "Lemokey"),
    ("anne pro", "Anne Pro"),
    ("akko", "Akko"),
    ("aula", "Aula"),
    ("ajazz", "Ajazz"),
    ("mchose", "MCHOSE"),
    ("attack shark", "Attack Shark"),
    ("gulikit", "GuliKit"),
    ("easysmx", "EasySMX"),
    ("machenike", "Machenike"),
    ("thrustmaster", "Thrustmaster"),
    # Popular in Turkey (Havit, Monster Pusat, Bloody, James Donkey, Gamepower, Rampage, GameBooster, etc.)
    ("havit", "Havit"),
    ("gamenote", "Havit"),
    ("fuxi", "Havit"),
    ("h2002", "Havit"),
    ("monster", "Monster"),
    ("pusat", "Monster Pusat"),
    ("bloody", "Bloody"),
    ("a4tech", "A4Tech / Bloody"),
    ("james donkey", "James Donkey"),
    ("gamepower", "Gamepower"),
    ("gamebooster", "GameBooster"),
    ("rampage", "Rampage"),
    ("fantech", "Fantech"),
    ("redragon", "Redragon"),
    ("trust ", "Trust GXT"),
    ("gxt ", "Trust GXT"),
    ("omen", "HP Omen"),
    ("legion", "Lenovo Legion"),
    ("alienware", "Alienware"),
    ("inca", "Inca"),
    ("frisby", "Frisby"),
]

# Ecosystem VIDs whose unclaimed peripherals should auto-register cleanly
KNOWN_ECOSYSTEM_VIDS: dict[int, str] = {
    0x373B: "ATK / Madlions",
    0x3554: "Wraith / Compx",
    0x2E3C: "Wraith",
    0x36A7: "WLmouse",
    0x3710: "Pulsar",
    0x3837: "MCHOSE",
    0x291D: "MCHOSE",
    0x10D6: "VXE",
    0x3367: "Endgame Gear",
    0x352D: "DrunkDeer",
    0x31E3: "Wooting",
    0x3434: "Keychron",
    0x3151: "Akko / MonsGeek",
    0x413D: "BigBig Won",
    0x4131: "BigBig Won",
    0x040B: "Havit",
    0x0D8C: "C-Media USB Audio",
    0x0B05: "ASUS ROG / TUF",
    0x09DA: "Bloody / A4Tech",
    0x0FD9: "Elgato",
    0x1E7D: "ROCCAT",
    0x10F5: "Turtle Beach",
    0x320F: "Evision / Gaming KB",
}

# Common OEM USB controller VIDs used by external driverless gaming keyboards in Turkey
# (Monster Pusat, Rampage, Gamepower, James Donkey, GameBooster, Fantech, Redragon, Aula, Ajazz)
EXTERNAL_KB_OEM_VIDS: dict[int, str] = {
    0x258A: "Gaming Keyboard (Sino Wealth)",
    0x04D9: "Gaming Keyboard (Holtek)",
    0x0C45: "Gaming Keyboard (Sonix)",
    0x1A2C: "Gaming Keyboard",
    0x1C4F: "Gaming Keyboard",
}


def _load_catalog() -> list[dict[str, Any]]:
    return load_effective_catalog().get("devices", [])


class DeviceManager:
    """Discovers built-in, catalog-defined, and manually added USB peripherals."""

    def __init__(self, config: ConfigManager | None = None) -> None:
        self.config = config
        self.device_lock = threading.RLock()
        self._devices: dict[str, BaseDevice] = {}
        self.catalog: list[dict[str, Any]] = _load_catalog()
        # Preserve explicit hides across releases. Track actual adapter matches per scan.
        self._interfaces = {}
        self._pairs: dict[str, tuple[int, int]] = {}
        self.native_names: dict[tuple[int, int], str] = {}
        if self.config is not None:
            try:
                last_ver = str(self.config.get_all().get("app", {}).get("last_seen_version") or "")
                if last_ver != APP_VERSION:
                    self.config.set_app_setting("last_seen_version", APP_VERSION)
            except Exception:
                pass

    def scan(self) -> list[dict[str, Any]]:
        """Explicit full scan, including catalog and preference changes."""
        with self.device_lock:
            self.catalog = _load_catalog()
            self._scan(hid.enumerate(), full=True)
            return [dev.get_info().to_dict() for dev in self._devices.values()]

    def refresh_connections(self) -> set[str]:
        """Return only removed, added or replaced IDs after a Windows device event."""
        with self.device_lock:
            before = self._devices.copy()
            self._scan(hid.enumerate(), full=False)
            return {key for key in before.keys() | self._devices.keys()
                    if before.get(key) is not self._devices.get(key)}

    def _scan(self, interfaces, *, full: bool) -> None:
        snapshot = {}
        for row in interfaces:
            pair = row["vendor_id"], row["product_id"]
            snapshot.setdefault(pair, set()).add(tuple(row.get(k) for k in
                ("path", "usage_page", "usage", "interface_number", "serial_number")))
        changed = {p for p in self._interfaces.keys() | snapshot.keys()
                   if snapshot.get(p) != self._interfaces.get(p)}
        if full:
            self.close_all()
            self.native_names.clear()
        else:
            for pair in changed:
                self.native_names.pop(pair, None)
            for key, dev in list(self._devices.items()):
                if self._pairs.get(key) in changed:
                    self._pairs.pop(key, None)
                    del self._devices[key]
                    try:
                        dev.close()
                    except Exception:
                        pass

        # Keep live handles, battery caches and reader threads for unchanged receivers.
        all_hid = interfaces if full else [row for row in interfaces
            if (row["vendor_id"], row["product_id"]) in changed]
        hidden_pairs = self.config.get_hidden_device_pairs() if self.config else set()
        claimed_pairs: set[tuple[int, int]] = set()
        superseded_pairs: set[tuple[int, int]] = set()
        old_pads = {k for k, d in self._devices.items() if isinstance(d, UniversalGamepad)
                    and not k.startswith("auto-")}

        # 1. Native dedicated adapters
        for adapter_cls in ADAPTER_CLASSES:
            try:
                dev = adapter_cls.detect(all_hid)
                if dev is not None:
                    info = dev.get_info()
                    pair = (info.vendor_id, info.product_id)
                    self.native_names[pair] = info.name
                    claimed_pairs.add(pair)
                    superseded_pairs.add(pair)
                    if pair in hidden_pairs or info.id in self._devices:
                        dev.close()
                        continue
                    self._pairs[info.id] = pair
                    self._devices[info.id] = dev
                    if isinstance(dev, WraithW1):
                        dev.on_status = getattr(self, "on_w1_status", None)
            except Exception as exc:
                print(f"[DeviceManager] Error detecting {adapter_cls.__name__}: {exc}")

        # 1b. Multi-brand protocol families (Headsets, Logitech G / Compx / ASUS ROG mice, Gamepads)
        for family_cls in (UniversalHeadset, LogitechGMouse, CompxMouse, AsusRogMouse, UniversalGamepad):
            try:
                # XInput slot ownership depends on the entire gamepad set.
                pads = family_cls is UniversalGamepad
                for dev in family_cls.detect_all(interfaces if pads else all_hid):
                    info = dev.get_info()
                    pair = (info.vendor_id, info.product_id)
                    if pads and info.id in old_pads:
                        old_pads.remove(info.id)
                        previous = self._devices[info.id]
                        if previous.xinput_slot == dev.xinput_slot:
                            dev.close()
                            continue
                        previous.close()
                        del self._devices[info.id]
                    if (pair in claimed_pairs and family_cls is not UniversalGamepad) or info.id in self._devices:
                        dev.close()
                        continue
                    self.native_names[pair] = info.name
                    claimed_pairs.add(pair)
                    superseded_pairs.add(pair)
                    if pair in hidden_pairs:
                        dev.close()
                        continue
                    self._pairs[info.id] = pair
                    self._devices[info.id] = dev
                if pads:
                    for key in old_pads:
                        self._pairs.pop(key, None)
                        stale = self._devices.pop(key)
                        stale.close()
                        self.native_names.pop((stale.vendor_id, stale.product_id), None)
            except Exception as exc:
                print(f"[DeviceManager] Error detecting {family_cls.__name__}: {exc}")

        # Reuse the same snapshot for catalog and custom devices.
        connected_pairs = {(d["vendor_id"], d["product_id"]) for d in all_hid}

        # 2. Catalog-driven devices (e.g. other Logitech G headsets & mice)
        for entry in self.catalog:
            vid = int(entry["vid"], 16)
            for pid_hex in entry.get("pids", []):
                pid = int(pid_hex, 16)
                pair = (vid, pid)
                if pair in claimed_pairs or pair not in connected_pairs:
                    continue
                # Shared OEM IDs can also occur on unrelated keyboards or receivers.
                expected = {"windows_mouse": 2, "windows_keyboard": 6}.get(entry.get("protocol"))
                if expected and not any(row["vendor_id"] == vid and row["product_id"] == pid
                                        and row.get("usage_page") == 1 and row.get("usage") == expected
                                        for row in all_hid):
                    continue
                if entry["id"] in self._devices:
                    continue
                claimed_pairs.add(pair)
                superseded_pairs.add(pair)
                if pair in hidden_pairs:
                    continue
                dev_obj: BaseDevice = GenericUSBDevice(
                    entry["id"], entry["name"], entry["brand"], entry["category"], vid, pid, entry.get("protocol", "generic")
                )
                self._pairs[entry["id"]] = pair
                self._devices[entry["id"]] = dev_obj

        # 2b. Smart Brand & Wraith Ecosystem Auto-Detection (ATK, Havit, Monster Pusat, Madlions, Lamzu, etc.)
        by_pair: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for d in all_hid:
            key = (d["vendor_id"], d["product_id"])
            if key[0] in IGNORED_VIDS or key in IGNORED_INTERNAL_PAIRS:
                superseded_pairs.add(key)
                continue
            if key in claimed_pairs:
                continue
            by_pair.setdefault(key, []).append(d)

        for (vid, pid), ifaces in by_pair.items():
            if is_internal_laptop_hid(vid, pid, ifaces):
                superseded_pairs.add((vid, pid))
                continue
            prod = next((x.get("product_string") for x in ifaces if x.get("product_string")), "") or ""
            mfr = next((x.get("manufacturer_string") for x in ifaces if x.get("manufacturer_string")), "") or ""
            combined = f"{mfr} {prod}".lower()

            matched_brand: str | None = None
            for kw, brand_label in KNOWN_BRAND_KEYWORDS:
                if kw in combined:
                    matched_brand = brand_label
                    break
            if matched_brand is None and vid in KNOWN_ECOSYSTEM_VIDS:
                # Skip internal ASUS AURA motherboard LED controllers (not a peripheral)
                if vid == 0x0B05 and ("aura" in combined or "motherboard" in combined or "led controller" in combined):
                    continue
                matched_brand = KNOWN_ECOSYSTEM_VIDS[vid]
            if matched_brand is None and vid in EXTERNAL_KB_OEM_VIDS:
                # Recognize external driverless USB gaming keyboards (Monster Pusat, Rampage, GameBooster, etc.)
                usages_oem = {(x["usage_page"], x["usage"]) for x in ifaces}
                if (0x0001, 0x0006) in usages_oem:
                    matched_brand = EXTERNAL_KB_OEM_VIDS[vid]
            if matched_brand is None:
                continue

            # Infer peripheral category accurately from HID usages & product name
            cat = classify_hid_category(ifaces)

            clean_name = prod.strip() or f"{matched_brand} {cat.title()}"
            dev_id = f"auto-{vid:04x}-{pid:04x}"
            if dev_id in self._devices:
                continue
            claimed_pairs.add((vid, pid))
            superseded_pairs.add((vid, pid))
            if (vid, pid) in hidden_pairs:
                continue

            if cat == "gamepad":
                dev_obj = UniversalGamepad(dev_id, clean_name, matched_brand, "xinput", vid, pid, ifaces[0]["path"])
            else:
                dev_obj = GenericUSBDevice(dev_id, clean_name, matched_brand, cat, vid, pid, "auto_brand")
            self._pairs[dev_id] = (vid, pid)
            self._devices[dev_id] = dev_obj

        # 3. Auto-purge stale manual devices superseded by native drivers/filters, then load remaining custom devices
        if self.config is not None:
            if superseded_pairs:
                self.config.purge_custom_devices_by_pairs(superseded_pairs)
            for cdev in self.config.get_custom_devices():
                try:
                    vid = int(str(cdev["vid"]), 16)
                    pid = int(str(cdev["pid"]), 16)
                except Exception:
                    continue
                if (vid, pid) in claimed_pairs or (vid, pid) in hidden_pairs or (vid, pid) not in connected_pairs:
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
                self._pairs[cdev["id"]] = (vid, pid)
                self._devices[cdev["id"]] = dev_obj
                claimed_pairs.add((vid, pid))

        self._interfaces = snapshot

    def hidden_devices(self) -> list[dict[str, Any]]:
        """Use the latest scan, including devices hidden before driver support was recorded."""
        with self.device_lock:
            if self.config is None:
                return []
            details = self.config.get_all().get("hidden_details", {})
            rows = []
            for vid, pid in sorted(self.config.get_hidden_device_pairs()):
                key = f"0x{vid:04X}:0x{pid:04X}"
                saved = details.get(key, {})
                native = self.native_names.get((vid, pid))
                rows.append({
                    "vid": vid, "pid": pid, "key": key,
                    "name": native or saved.get("name") or key,
                    "native": bool(native),
                    "new_driver": bool(native) and saved.get("native") is False,
                })
            return rows

    def discover_unknown_devices(self) -> list[dict[str, Any]]:
        """List connected USB HID peripherals not yet claimed by Perixis."""
        with self.device_lock:
            # Reuse scan results. Logitech get_info() can issue HID feature probes.
            known_pairs = set(self._pairs.values())
            if self.config is not None:
                known_pairs.update(self.config.get_hidden_device_pairs())
            # Also ignore Logitech G HUB virtual keyboard (046D:C232)
            known_pairs.add((0x046D, 0xC232))

            grouped: dict[tuple[int, int], dict[str, Any]] = {}
            ifaces_by_key: dict[tuple[int, int], list[dict[str, Any]]] = {}
            for d in hid.enumerate():
                vid = d["vendor_id"]
                pid = d["product_id"]
                if vid in IGNORED_VIDS or (vid, pid) in known_pairs or (vid, pid) in IGNORED_INTERNAL_PAIRS:
                    continue
                key = (vid, pid)
                ifaces_by_key.setdefault(key, []).append(d)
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
            for key, item in grouped.items():
                if is_internal_laptop_hid(key[0], key[1], ifaces_by_key.get(key, [])):
                    continue
                probe = probe_usb_protocol(*key, interfaces=ifaces_by_key[key])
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

    def list_devices(self) -> dict[str, BaseDevice]:
        """Snapshot of the mapping. Hold device_lock across HID operations."""
        with self.device_lock:
            return self._devices.copy()

    @property
    def devices(self) -> dict[str, BaseDevice]:
        return self.list_devices()

    def get(self, device_id: str) -> BaseDevice | None:
        with self.device_lock:
            return self._devices.get(device_id)

    def close_all(self) -> None:
        with self.device_lock:
            for dev in self._devices.values():
                try:
                    dev.close()
                except Exception:
                    pass
            self._devices.clear()
            self._pairs.clear()
            self._interfaces.clear()
