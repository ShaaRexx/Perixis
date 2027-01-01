"""Windows pointer controls shared by all mouse adapters."""
import ctypes
from typing import Any

SPI_GETMOUSESPEED = 0x0070
SPI_SETMOUSESPEED = 0x0071
SPI_GETMOUSE = 0x0003
SPI_SETMOUSE = 0x0004
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02


def get_windows_mouse_settings() -> dict[str, Any]:
    user32 = ctypes.windll.user32
    speed = ctypes.c_int(10)
    if not user32.SystemParametersInfoW(SPI_GETMOUSESPEED, 0, ctypes.byref(speed), 0):
        raise OSError("SPI_FAILED")
    params = (ctypes.c_int * 3)()
    if not user32.SystemParametersInfoW(SPI_GETMOUSE, 0, ctypes.byref(params), 0):
        raise OSError("SPI_FAILED")
    return {
        "pointer_speed": speed.value,
        "enhance_precision": bool(params[2]),
    }


def set_windows_pointer_speed(speed: int) -> int:
    clamped = max(1, min(20, int(speed)))
    if not ctypes.windll.user32.SystemParametersInfoW(
        SPI_SETMOUSESPEED, 0, clamped, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
    ):
        raise OSError("SPI_FAILED")
    return clamped


def set_windows_enhance_precision(enabled: bool) -> bool:
    user32 = ctypes.windll.user32
    params = (ctypes.c_int * 3)()
    if not user32.SystemParametersInfoW(SPI_GETMOUSE, 0, ctypes.byref(params), 0):
        raise OSError("SPI_FAILED")
    params[2] = 1 if enabled else 0
    if not user32.SystemParametersInfoW(
        SPI_SETMOUSE, 0, ctypes.byref(params), SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
    ):
        raise OSError("SPI_FAILED")
    return bool(enabled)
