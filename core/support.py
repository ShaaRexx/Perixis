"""Shared capabilities. No I/O, device discovery, or protocol writes here."""

WINDOWS = {
    "keyboard": ("game_mode", "media_keys"),
    "mouse": ("pointer_speed", "enhance_precision"),
    "headset": ("audio",),
}
G733 = ("battery", "rgb", "sidetone", "audio", "eq")
SENSOR = ("dpi", "dpi_slot", "polling_rate", "lod", "motion_sync", "debounce", "ripple", "angle_snap")
W1 = ("battery", *SENSOR, *WINDOWS["mouse"], "sleep")
HIDPP_MOUSE = ("dpi", "polling_rate", "battery")
XINPUT = ("battery", "vibration", "input_test")
READINGS = {"battery", "input_test", "dpi_read"}
CONTROLS = {
    "mouse": {*SENSOR, "sleep"},
    "headset": {"rgb", "eq", "sidetone", "lighting", "surround_71", "inactive_min", "mic_led"},
    "gamepad": {"vibration", "lightbar", "triggers", "player_leds"},
}

# Only record complete, physical verification here, with the exact USB pair,
# capabilities and a test reference. A simulated response is not a physical test.
VERIFIED: dict[tuple[int, int], tuple[frozenset[str], str]] = {}


def mouse_features(known, writable=False):
    caps = list(WINDOWS["mouse"])
    if known:
        caps.append("battery")
        if writable:
            caps.extend(SENSOR)
    return caps


def gamepad_features(kind, usb, xinput):
    caps = list(XINPUT) if xinput else []
    if usb and kind in ("dualsense", "ds4"):
        caps.append("lightbar")
        if kind == "dualsense":
            caps.extend(("triggers", "player_leds"))
    return caps


def headset_features(meta):
    family = meta["family"]
    wired = meta.get("wired", False)
    caps = ["audio"]
    if not wired and family in ("steelseries_nova", "steelseries_arctis", "corsair_void",
                                "hyperx_flight", "hyperx_alpha", "blk_5565", "asus_headset"):
        caps.append("battery")
    if family in ("steelseries_nova", "steelseries_arctis", "corsair_void", "asus_headset"):
        caps.append("sidetone")
    if not wired and family in ("steelseries_nova", "steelseries_arctis", "hyperx_alpha"):
        caps.append("inactive_min")
    if family == "steelseries_nova":
        caps.append("mic_led")
    for feature, flag, families in (
        ("lighting", "has_lighting", ("asus_headset", "corsair_void", "razer_headset", "asus_fusion_300")),
        ("eq", "has_hw_eq", ("steelseries_nova", "asus_headset", "asus_fusion_300")),
        ("surround_71", "has_hw_71", ("asus_headset", "asus_fusion_300")),
    ):
        if family in families and meta.get(flag, family != "asus_fusion_300"):
            caps.append(feature)
    return caps


def describe(category, capabilities, pair=None):
    """Classify only declared features. Unknown flags cannot confer support."""
    caps = list(dict.fromkeys(capabilities))
    hardware = [c for c in caps if c in CONTROLS.get(category, ())]
    readings = [c for c in caps if c in READINGS]
    windows = [c for c in caps if c in WINDOWS.get(category, ())]
    level = "basic" if windows else "identified"
    evidence = VERIFIED.get(pair)
    if hardware or readings:
        level = "partial"
        if hardware and evidence and evidence[0] == set(caps) and evidence[1]:
            level = "full"
    return {"level": level, "hardware": hardware, "readings": readings, "windows": windows}
