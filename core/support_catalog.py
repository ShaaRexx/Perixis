"""Catalog potential, built from the same capability rules as connected devices.

A USB identity may match several HID interfaces. List it once, preferring the
specialized driver. Runtime detection can still fall back to Windows controls.
"""
from core import support
from devices.brands.asus.mouse import ASUS_MICE, ASUS_INTERNAL_EXCLUDED_PIDS
from devices.brands.gamepower.keyboard import SINO_WEALTH_VID, GAMEPOWER_PID
from devices.brands.logitech.g733 import G733_PIDS, LOGITECH_VID
from devices.brands.logitech.mouse import LOGITECH_MICE
from devices.brands.wraith.w1 import PIXART_VID, WRAITH_W1_PIDS
from devices.categories.gamepad import GAMEPAD_MODELS
from devices.categories.headset import HEADSET_MODELS
from devices.protocols.compx import COMPX_MICE


def inventory(catalog):
    """No HID calls, COM lookups, reader threads, or live configuration changes."""
    records = {}

    def add(pair, meta, category, driver, caps, condition=None):
        previous = records.get(pair)
        if previous and previous["driver"] != "Windows":
            raise ValueError(f"Conflicting adapters for {pair}")
        records[pair] = {
            "id": meta["id"], "name": meta["name"], "brand": meta["brand"],
            "category": category, "usb": "%04X:%04X" % pair, "driver": driver,
            "condition": condition, "support": support.describe(category, caps, pair),
        }

    for entry in catalog:
        category = entry["category"]
        for pid in entry["pids"]:
            add((int(entry["vid"], 16), int(pid, 16)), entry, category,
                "Windows", support.WINDOWS.get(category, ()))

    for pid in G733_PIDS:
        add((LOGITECH_VID, pid), dict(id="logitech-g733", name="Logitech G733", brand="Logitech"),
            "headset", "HID++", support.G733, "hidpp")
    for pid in WRAITH_W1_PIDS:
        add((PIXART_VID, pid), dict(id="wraith-w1", name="Wraith W1 Freestyle", brand="Wraith"),
            "mouse", "Wraith W1", support.W1)
    add((SINO_WEALTH_VID, GAMEPOWER_PID),
        dict(id="gamepower-kb", name="Gamepower (Sino Wealth)", brand="Gamepower"),
        "keyboard", "Gamepower", support.WINDOWS["keyboard"])
    for pair, meta in HEADSET_MODELS.items():
        add(pair, meta, "headset", meta["family"], support.headset_features(meta))
    for pair, meta in GAMEPAD_MODELS.items():
        sony = meta["kind"] in ("dualsense", "ds4")
        add(pair, meta, "gamepad", "Sony USB" if sony else "XInput",
            support.gamepad_features(meta["kind"], sony, not sony), "usb" if sony else "xinput")
    for pid, meta in LOGITECH_MICE.items():
        add((LOGITECH_VID, pid), dict(meta, brand="Logitech"), "mouse", "HID++",
            (*support.WINDOWS["mouse"], *support.HIDPP_MOUSE), "hidpp")
    for pair, meta in ASUS_MICE.items():
        if pair[1] not in ASUS_INTERNAL_EXCLUDED_PIDS:
            add(pair, meta, "mouse", "ASUS", support.mouse_features(True))
    for pair, meta in COMPX_MICE.items():
        add(pair, meta, "mouse", "Compx", support.mouse_features(True, meta.get("hw_write_verified") is True))
    return sorted(records.values(), key=lambda r: (r["name"].casefold(), r["usb"]))
