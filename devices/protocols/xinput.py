"""XInput discovery, battery and vibration for verified controller slots."""
import ctypes
import time
from functools import lru_cache
from typing import Any


class XINPUT_VIBRATION(ctypes.Structure):
    _fields_ = [("wLeftMotorSpeed", ctypes.c_ushort), ("wRightMotorSpeed", ctypes.c_ushort)]


class XINPUT_BATTERY_INFORMATION(ctypes.Structure):
    _fields_ = [("BatteryType", ctypes.c_ubyte), ("BatteryLevel", ctypes.c_ubyte)]


class XINPUT_STATE(ctypes.Structure):
    """XINPUT_STATE with the nested XINPUT_GAMEPAD fields in wire order."""
    _fields_ = [("packet", ctypes.c_uint32), ("buttons", ctypes.c_uint16),
                ("lt", ctypes.c_uint8), ("rt", ctypes.c_uint8),
                ("lx", ctypes.c_int16), ("ly", ctypes.c_int16),
                ("rx", ctypes.c_int16), ("ry", ctypes.c_int16)]


def read_inputs(slot: int) -> dict[str, Any]:
    if type(slot) is not int or slot not in range(4):
        return {"ok": False}
    xi = _load_xinput()
    state = XINPUT_STATE()
    if not xi or not hasattr(xi, "XInputGetState") or xi.XInputGetState(slot, ctypes.byref(state)):
        return {"ok": False}
    return {"ok": True, **{name: getattr(state, name) for name, _ in state._fields_}}


@lru_cache(maxsize=1)
def _load_xinput():
    for dll in ("xinput1_4.dll", "xinput9_1_0.dll", "xinput1_3.dll"):
        try:
            return ctypes.WinDLL(dll)
        except OSError:
            continue
    return None


def connected_slots():
    xi = _load_xinput()
    if not xi or not hasattr(xi, "XInputGetState"):
        return []
    return [slot for slot in range(4) if xi.XInputGetState(slot, ctypes.create_string_buffer(16)) == 0]


def get_battery(slot: int) -> dict[str, Any]:
    xi = _load_xinput()
    if xi is None or not hasattr(xi, "XInputGetBatteryInformation"):
        return {"available": False, "percent": None, "charging": False}
    info = XINPUT_BATTERY_INFORMATION()
    res = xi.XInputGetBatteryInformation(slot, 0, ctypes.byref(info))
    if res != 0:
        return {"available": False, "percent": None, "charging": False}
    # BatteryType: 0=disconnected, 1=wired, 2=alkaline, 3=nimh
    # XInput only supplies a category. Never synthesize percentages or charge state.
    levels = ("empty", "low", "medium", "full")
    level = levels[info.BatteryLevel] if info.BatteryType in (2, 3) and info.BatteryLevel < len(levels) else None
    return {"available": level is not None, "level": level, "percent": None,
            "wired": info.BatteryType == 1, "charging": False}


def rumble_pulse(slot: int, left: int = 38000, right: int = 38000, duration_s: float = 0.45) -> bool:
    xi = _load_xinput()
    if xi is None or not hasattr(xi, "XInputSetState"):
        return False

    if slot not in connected_slots():
        return False
    vib = XINPUT_VIBRATION(left, right)
    if xi.XInputSetState(slot, ctypes.byref(vib)) != 0:
        return False
    try:
        time.sleep(duration_s)
    finally:
        stopped = xi.XInputSetState(slot, ctypes.byref(XINPUT_VIBRATION()))
    return stopped == 0
